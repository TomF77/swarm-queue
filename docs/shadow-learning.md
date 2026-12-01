# Evidence-aware shadow learning

Use `swarm_queue.learning` explicitly for local recommendations. The caller supplies eligible alternatives and an already authorised project. The result is advisory. The existing agent remains the normal task-selection entry point.

A reviewed outcome is immutable and belongs to one exact project, workflow, task type, method, version and model. Repeating the same project/task/attempt and payload is idempotent. A changed payload raises an error. Future timestamps are rejected at admission. Reliability starts at Beta(1,1) and discounted successes and failures move the estimate in opposite directions. The default evidence half-life is 30 days. The resulting spread describes the discounted model. If a new event falls after the supplied evaluation time during a concurrent read, retry the failed recommendation with a fresh UTC time. The 20% exploration setting selects among the least-sampled eligible contexts. Curated memory lessons require explicit projects and matching workflow, current approval, and a future expiry. A newer version replaces the previous one immediately.

## Reproduce locally

From the repository root with Python 3.10 or later:

```text
python -m unittest discover -s tests -v
python simulate.py
```

The simulation uses generated outcomes. Its legacy policy omits scheduled evaporation and its evidence policy discounts per project visit. It provides three illustrative comparisons using equal costs and values.

## Run the demo emulator

Install the optional SDK into an isolated environment with `python -m pip install ".[firestore-emulator]"`. Install Firebase CLI and Java 21 or newer. With the emulator stopped, run this from the repository root in PowerShell:

```powershell
$env:MYCELIUM_EMULATOR_TEST = '1'
try {
    firebase emulators:exec --only firestore --project demo-mycelium --config firebase.json 'python -m unittest discover -s tests -v'
} finally {
    Remove-Item Env:MYCELIUM_EMULATOR_TEST
}
```

The CLI supplies the emulator host. The adapter accepts only `127.0.0.1:8080`, uses anonymous SDK credentials and always selects `demo-mycelium`. It retries an explicitly aborted create up to twice. An ambiguous write error is propagated so the caller can retry the exact payload. An exact-context read fails if it exceeds 1,000 records. Its deny-all rules apply to direct clients. The server SDK bypasses those rules. An application must derive project and reviewer permissions from verified identity before calling this interface. The example uses synthetic data. Keep all activity on the local demo project.

[Firebase emulator documentation](https://firebase.google.com/docs/emulator-suite/connect_firestore)
