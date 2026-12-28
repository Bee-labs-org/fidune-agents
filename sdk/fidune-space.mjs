// Fidune Space SDK v1 as an ES module: `import { Fidune } from "./fidune-space.mjs"` (copy both files).
import "./fidune-space.js";

export const Fidune = globalThis.Fidune;
// AI through Fidune (alpha, off by default): `await ai.text({class: "text.fast", messages: [...]})`.
export const ai = Fidune.ai;
export default Fidune;
