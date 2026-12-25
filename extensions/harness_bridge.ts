// Round 9: live/model transport bridge DISABLED. The prior bridge invoked harness/llm.py without
// an authoritative bound reservation. Until TypeScript can securely consume Python ProviderGate
// authorisations, it must refuse before reading keys, spawning Python or reaching transport.
import { Type } from "@earendil-works/pi-ai";
export default function (pi: any) {
  pi.registerTool({
    name: "harness_llm",
    description: "DISABLED operational-readiness gate: Aetherius-managed model calls require a bound Python ProviderGate reservation. No live calls in Round 9.",
    parameters: Type.Object({
      agent: Type.Optional(Type.String()), user: Type.String(), tier: Type.Optional(Type.String()), max_tokens: Type.Optional(Type.Number()),
    }),
    async execute() {
      return { content: [{ type: "text", text: JSON.stringify({ ok:false, disabled:true, error:"ProviderGateUnavailable: TypeScript harness bridge is disabled before key access/transport. Use mocked Python ProviderGate tests only; ordinary Pi conversation provider access is separate and not controlled by the Aetherius ledger." }) }] };
    },
  });
}
