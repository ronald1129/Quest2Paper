# Waiting for long local numerical jobs

For a long local computation assigned to a statistics producer, use the task packet's local_job runner. Supply the existing authorized command as an argument vector, the producer reservation ID, and an estimate. Start it once from the project, in the foreground and under the task sandbox. Retain the host session handle. The job uses the project root as its working directory. Use the project's Python environment and all existing numerical qualification, scope, budget and evidence rules.

Example for a 20-minute analysis with an observable step counter:

    python -B <skill>/scripts/wait_local_job.py --run <project>/runs/main --task <reservation-id> --job simulation --estimate-seconds 1200 --progress working/simulation-step.json -- python analysis.py

The first progress check is the estimate plus 60 seconds. Supply a positive --check-seconds to override the interval. The child should atomically replace its own small progress JSON with an increasing integer "step" (zero or greater). Use a fresh, job-specific path. A new or increasing positive step extends the wait locally. An unchanged, regressing, absent or malformed step produces a NEEDS_ATTENTION diagnostic. The runner stays attached and owns the live process while the specialist decides. Identical consecutive alerts are suppressed. Reaching the estimate alone does not terminate the calculation.

Normal completion and failure return immediately with the child's exit code recorded. Read the actual outputs and apply the existing evidence rules. Each run/local-jobs/<job-key>/ directory stores child.log and events.jsonl. Task ID and job name determine the key. Reusing that pair refuses a second launch, including after an interrupted host session. Reconcile the previous attempt before authorizing another one. A missing terminal event means unconfirmed. Use this runner for foreground programs that own their child processes and exit only after the work finishes.

To cancel just this job, run the same helper with --run, --task, --job and --cancel-job, then wait for the terminal event. Existing run pause/cancel also stops the local job. Keep reconciliation, actual exit evidence and native handoff separate. Cancellation of detached or remote work is outside this runner's scope.

Keep ordinary waits inside a single host tool operation. Retain the original foreground session on every yield. Forward only an attention diagnostic or terminal result to the specialist. Independently ready agents can continue. The coordinator owns user-facing status updates. Do not alternate agent sleep and status messages. If the host interrupts the session, inspect its handle and job log before any retry.


For Codex on a host with exec_command and write_stdin, keep the following loop in ONE functions.exec invocation. Set cmd to the quoted runner command for the authorized project. A quiet PTY timeout stays inside the loop. Keep the cell alive and resume the same cell after an attention event. If the chat wrapper yields early, use a long bounded wait on that cell; do not launch another shell. Honor pause/cancel during the wait.

    let r = await tools.exec_command({cmd, yield_time_ms: 1000});
    while (r.session_id != null && r.exit_code == null) {
      if (r.output && r.output.includes("NEEDS_ATTENTION")) {
        text(r.output); await yield_control();
      }
      r = await tools.write_stdin({session_id:r.session_id, chars:"", yield_time_ms:15000});
    }
    text({exit_code:r.exit_code, output:r.output});
