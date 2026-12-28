# Security

Install agent hooks only in trusted projects. Review generated files, permissions and PATH resolution before activation. Prefixing a command changes which shell rules match. Avoid blanket approvals for the wrapper, which can run arbitrary programs. The Codex adapter emits the PreToolUse allow decision required for matching input rewrites. It does not register a PermissionRequest hook. [Integration limits and removal](INTEGRATIONS.md).

Use `run` only with trusted, finite programs. It buffers output in memory. Neither `compress` nor `--keep` redacts secrets. Unknown input and some protected logs are returned in full. Inspect logs before forwarding them to a model or publishing them.

Token counting uses a local vocabulary that tiktoken downloads on first use. The optional live agent harnesses send synthetic examples or selected local captures to your configured agent provider and may consume quota. They run outside CI. Inspect captures before using them and avoid sharing debug output.

Use [private vulnerability reporting](https://github.com/tamurtariq/failrecall/security/advisories/new) to disclose security issues. Include a minimal synthetic example and the affected version.

The demo and saved-log comparison are local. The benchmark runs real programs. A filter or wrapper executes with your permissions, inherits your environment and can access the network. Run only trusted commands. A temporary working directory provides no security boundary. Avoid sharing proprietary logs, secrets, paths or identifying evidence markers.
