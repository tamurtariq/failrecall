// OpenCode v2 project plugin. The agent retains control of execution.
import { Plugin } from "@opencode/plugin"
import { spawnSync } from "node:child_process"

export default Plugin.define({
  id: "failrecall",
  async setup(ctx) {
    const registration = await ctx.tool.hook("execute.before", event => {
      if (!["shell", "bash"].includes(event.tool) || typeof event.input?.command !== "string") return
      if (process.env.FAILRECALL_DISABLE === "1") return
      if (!/^(?:python3? +\-m +pytest|pytest|go +test|node +--test|jest|vitest +run|cargo +test|mvn +test)(?: |$)/.test(event.input.command)) return
      const result = spawnSync("failrecall", ["hook", "opencode"], {
        input: JSON.stringify({
          hook_event_name: "PreToolUse", tool_name: "Bash",
          tool_input: {command: event.input.command, run_in_background: event.input.run_in_background}
        }),
        encoding: "utf8", timeout: 4000, windowsHide: true, shell: false
      })
      if (result.status !== 0) return
      try {
        const {command} = JSON.parse(result.stdout)
        if (command === "failrecall run -- " + event.input.command) {
          event.input = {...event.input, command}
        }
      } catch { /* Leave the original request untouched. */ }
    })
    return () => registration.dispose()
  }
})
