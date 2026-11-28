import { Plugin } from "@opencode/plugin";
import { startReporter } from "./reporter.js";

export default Plugin.define({
  id: "agent-deck.execution",
  setup: startReporter,
});
