import { Plugin } from "@opencode/plugin";
import { startDeck } from "./deck.js";
import { startReporter } from "./reporter.js";

export default Plugin.define({
  id: "agent-deck.execution",
  async setup(ctx) {
    const stops = await Promise.all([startReporter(ctx), startDeck(ctx)]);
    return async () => { await Promise.all(stops.map(stop => stop())); };
  },
});
