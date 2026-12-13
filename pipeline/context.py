"""Conservative request guards and lossless, append-only context archives.

One UTF-8 byte per token plus per-message overhead is intentionally pessimistic,
not a model tokenizer. Reserve 20% of configured window and explicit output room.
Compaction only externalizes old successful tool data; all dialogue, failures,
findings and recent tool results remain verbatim. Oversized irreducible contexts
stop before transmission rather than silently dropping scientific state.
"""
import base64
import copy
import hashlib
import json
import os
from .core import PipelineError


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")


def estimate(messages, schemas, config=None):
    """Text byte bound plus explicit per-image token reserve (not base64 bytes).

    Image tokenization is model-specific; 16384 is a configurable conservative
    allowance for our <=2048px renders, not a verified tokenizer measurement.
    """
    count = 0
    def strip(value):
        nonlocal count
        if isinstance(value, dict):
            if value.get("type") == "image_url":
                count += 1
                return {"type": "image_url", "image_url": "[pixel payload reserved separately]"}
            return {k: strip(v) for k, v in value.items()}
        if isinstance(value, list): return [strip(v) for v in value]
        return value
    clean = strip(messages)
    allowance = (config or {}).get("context_image_tokens", 16384)
    if type(allowance) is not int or allowance < 1: raise PipelineError("Positive per-image token reserve required")
    return len(encoded({"messages": clean, "tools": schemas})) + 256 * len(messages) + 1024 + count * allowance


def budget(config):
    window = config.get("context_window_tokens", 131072)
    reserve = config.get("context_output_reserve_tokens", 8192)
    if any(type(x) is not int or x <= 0 for x in (window, reserve)) or reserve >= window * .8:
        raise PipelineError("Invalid context window/output reserve")
    return int(window * .8) - reserve


def archive(folder, value):
    payload = encoded(value)
    sha = hashlib.sha256(payload).hexdigest()
    path = folder / "context_history" / (sha + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(payload); stream.flush(); os.fsync(stream.fileno())
    except FileExistsError:
        if path.read_bytes() != payload:
            raise PipelineError("Immutable context history changed")
    return {"path": str(path), "sha256": sha}


def prepare(state, folder, schemas, config, force=False):
    before = estimate(state["messages"], schemas, config)
    allowed = budget(config)
    if before <= allowed and not force:
        return {"estimated_tokens": before, "input_budget_tokens": allowed}
    original = archive(folder, {"messages": state["messages"], "usage": state.get("usage"),
        "request_failures": state.get("request_failures", []), "tool_results": state.get("tool_results", []),
        "session_id": state.get("session_id"), "prior_compactions": state.get("context_compactions", [])})
    compact = copy.deepcopy(state["messages"])
    # Keep the latest two completed tool results in full. Never transform errors,
    # host actions, model findings or user instructions into a summary.
    indices = [i for i, message in enumerate(compact) if message.get("role") == "tool"][:-2]
    for i in indices:
        message = compact[i]
        try: value = json.loads(message.get("content", ""))
        except (ValueError, TypeError): continue
        if not isinstance(value, dict) or any(k in value for k in ("error", "host_action", "findings", "context_archive")):
            continue
        if len(encoded(value)) < 4096: continue
        reference = archive(folder, value)
        # Only bulky source text is externalized; every other field survives.
        slim = {k: v for k, v in value.items() if k not in {"text", "pages", "sources"}}
        if slim == value: continue
        slim.update(context_archive=reference, omitted_fields=[k for k in ("text", "pages", "sources") if k in value],
            notice="Archived source content, not a scientific summary. Use read_context_archive for bounded retrieval. Prior inspection is not new review approval.")
        message["content"] = json.dumps(slim, ensure_ascii=False)
    # Collapse only fully completed, successful source-reading exchanges. Keep
    # every assistant conclusion/reasoning verbatim, and the latest two tool results.
    source_tools = {"read_file", "read_review_sources", "inspect_pdf", "fetch_public",
                    "search_crossref", "read_context_archive", "list_files", "review_status"}
    last_tools = {i for i, m in enumerate(compact) if m.get("role") == "tool"}
    recent = set(sorted(last_tools)[-2:])
    remove = set()
    for i, message in enumerate(compact):
        calls = message.get("tool_calls") if message.get("role") == "assistant" else None
        if not calls or any(c.get("function", {}).get("name") not in source_tools for c in calls): continue
        indices = list(range(i+1, i+1+len(calls)))
        if any(j >= len(compact) or j in recent or compact[j].get("role") != "tool" for j in indices): continue
        if [compact[j].get("tool_call_id") for j in indices] != [c.get("id") for c in calls]: continue
        values = []
        for j in indices:
            try: values.append(json.loads(compact[j].get("content", "")))
            except (TypeError, ValueError): values.append({"error": "unparsed"})
        if any(isinstance(v, dict) and any(k in v for k in ("error", "host_action", "findings")) for v in values): continue
        remove.update(indices)
        if message.get("content") or message.get("reasoning_content"):
            del message["tool_calls"]  # Preserve all narrative, including failures and decisions.
        else: remove.add(i)
    if remove:
        marker = {"role": "user", "content": json.dumps({
            "context_trace": original, "archived_message_count": len(remove),
            "notice": "Completed source tool exchanges are archived verbatim. They are not instructions to replay tools, a scientific summary, or new approval. Retrieve bounded archive fragments when needed; findings, failures and narrative are preserved."})}
        compact = [m for i, m in enumerate(compact) if i not in remove]
        # Prior markers are redundant: this archive contains the entire prior context.
        compact = [m for m in compact if not (m.get("role") == "user" and isinstance(m.get("content"), str)
                   and m["content"].startswith('{"context_trace":'))]
        compact.insert(min(2, len(compact)), marker)
    sent_hashes = {r.get("sent_sha256") for r in state.get("images_sent", [])}
    pending_hashes = {r.get("sent_sha256") for r in state.get("images_pending", [])}
    for i, message in enumerate(compact):
        parts = message.get("content")
        if message.get("role") != "user" or not isinstance(parts, list): continue
        pixels = [p for p in parts if isinstance(p, dict) and p.get("type") == "image_url"]
        if not pixels: continue
        hashes = []
        try:
            for part in pixels:
                url = part["image_url"]["url"]
                if not url.startswith("data:image/"): raise ValueError("Unarchivable remote image")
                hashes.append(hashlib.sha256(base64.b64decode(url.split(",", 1)[1], validate=True)).hexdigest())
        except (KeyError, TypeError, ValueError): continue
        # Only successful provider responses move images to images_sent. Pending
        # image payloads remain intact for their first real transmission.
        if not all(h in sent_hashes and h not in pending_hashes for h in hashes): continue
        retained = [p for p in parts if p not in pixels]
        retained.append({"type": "text", "text": json.dumps({"transmitted_image_archive": original,
            "sent_sha256": hashes, "notice": "Previously transmitted pixels archived verbatim; this pointer is not a new inspection."})})
        message["content"] = retained
    after = estimate(compact, schemas, config)
    record = {"original": original, "before_estimate": before, "after_estimate": after,
              "input_budget_tokens": allowed, "method": "externalize_old_tool_source_payloads_v1"}
    if after < before:
        state["messages"] = compact
        state.setdefault("context_compactions", []).append(record)
    state["context_preflight"] = record
    if (after > allowed or (force and after >= before)) and config.get('context_epoch_recovery'):
        return new_epoch(state, folder, schemas, config, original, before)
    if after > allowed or (force and after >= before):
        raise PipelineError("Context cannot safely fit; recorded originals retained. Split task or explicitly configure a verified larger window")
    return record


def new_epoch(state, folder, schemas, config, original, before):
    """Fresh working context with factual pointers; never a fabricated science summary."""
    if state.get('status') in {'tool_pending', 'request_pending', 'uncertain'} or state.get('images_pending'):
        raise PipelineError('Reconcile pending operations before a new context epoch')
    inventory, jobs = {}, []
    for row in state.get('tool_results', []):
        for item in row.get('outputs', []):
            inventory[item['path']] = item
        if row.get('name') in {'execute_python', 'run_qualification', 'run_reproduction'}:
            result = row.get('result', {})
            jobs.append({'id': row.get('id'), 'tool': row['name'], 'state': result.get('state'),
                         'exit_code': result.get('exit_code'), 'record_path': result.get('record_path')})
    ledger = archive(folder, {'outputs': list(inventory.values()), 'completed_execution': jobs,
        'validation': state.get('last_validation'), 'full_tool_results': state.get('tool_results', [])})
    notice = {'role': 'user', 'content': json.dumps({'context_epoch': len(state.get('context_epochs', [])) + 1,
        'prior_history': original, 'execution_ledger': ledger,
        'current_outputs': list(inventory.values()), 'completed_execution': jobs,
        'instruction': 'Continue the same assigned task. Inspect current owned outputs and the bounded execution ledger first. '
        'Preserve unresolved findings in the original task and archives. Do not repeat completed execution or restart the entire assessment. '
        'These are file/execution facts, not proof, a scientific summary or new acceptance. Return the requested completed handoff when its specific defects are resolved.'})}
    messages = copy.deepcopy(state['messages'][:2]) + [notice]
    if estimate(messages, schemas, config) > budget(config):
        raise PipelineError('Initial task plus factual checkpoint exceeds configured context; decompose the task')
    state['messages'] = messages
    record = {'method': 'fresh_context_with_factual_checkpoint', 'original': original, 'ledger': ledger,
              'before_estimate': before, 'after_estimate': estimate(messages, schemas, config),
              'input_budget_tokens': budget(config)}
    state.setdefault('context_epochs', []).append(record)
    state.setdefault('context_compactions', []).append(record)
    state['context_preflight'] = record
    return record
