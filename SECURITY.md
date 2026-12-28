# Security

Use `run` only with trusted, finite programs. It buffers output in memory. Neither `compress` nor `--keep` redacts secrets. Unknown input and some protected logs are returned in full. Inspect logs before forwarding them to a model or publishing them.

Token counting uses a local vocabulary that tiktoken downloads on first use. The optional agent harness sends synthetic examples to your configured agent provider and may consume quota. It runs outside CI. Avoid sharing debug output.

Use [private vulnerability reporting](https://github.com/tamurtariq/failrecall/security/advisories/new) to disclose security issues. Include a minimal synthetic example and the affected version.

The demo and saved-log comparison are local. The benchmark runs real programs. A filter or wrapper executes with your permissions, inherits your environment and can access the network. Run only trusted commands. A temporary working directory provides no security boundary. Avoid sharing proprietary logs, secrets, paths or identifying evidence markers.
