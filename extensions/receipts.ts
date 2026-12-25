// Signed execution receipts using the device Secure Enclave (pi.keys) — addresses the reviewer's
// "caller-asserted identity" finding: a receipt payload is signed with a P-256 key that never
// leaves the device, and anyone with the public key can verify it.
import { Type } from "@earendil-works/pi-ai";
import * as crypto from "node:crypto";

const KEY_NAME = "harness-receipts";

function canonical(obj: any): string {
  if (obj === null || typeof obj !== "object") return JSON.stringify(obj);
  if (Array.isArray(obj)) return "[" + obj.map(canonical).join(",") + "]";
  const keys = Object.keys(obj).sort();
  return "{" + keys.map((k) => JSON.stringify(k) + ":" + canonical(obj[k])).join(",") + "}";
}

async function ensureKey(pi: any, ctx: any) {
  const existing = await pi.keys.get(KEY_NAME).catch(() => null);
  if (existing) return existing;
  const created = await pi.keys.create(KEY_NAME, { biometry: "none" });
  ctx?.ui?.notify?.("Created Secure Enclave signing key for harness receipts", "info");
  return created;
}

export default function (pi: any) {
  pi.registerTool({
    name: "receipt_sign",
    description:
      "Sign a canonical JSON receipt payload with the device's Secure Enclave key (biometry: none, created on first use). Returns {key, payload, canonical, publicKey, signatureBase64, algorithm}. Never exposes any private key (it cannot leave the enclave).",
    parameters: Type.Object({
      payload: Type.Any({ description: "JSON-serialisable receipt object, e.g. {taskId, sha256, actor, at}" }),
      reason: Type.Optional(Type.String({ description: "Human-readable signing reason" })),
    }),
    async execute(_id: string, params: any, _sig: AbortSignal, _u: any, ctx: any) {
      try {
        let rec = params.payload;
        if (typeof rec === "string") { try { rec = JSON.parse(rec); } catch { rec = { value: rec }; } }
        if (!rec || typeof rec !== "object") rec = { value: rec };
        const key = await ensureKey(pi, ctx);
        const canon = canonical(rec);
        const signatureBase64 = await pi.keys.sign(KEY_NAME, Buffer.from(canon, "utf8"), { reason: params.reason || "Sign harness receipt" });
        return {
          content: [{
            type: "text",
            text: JSON.stringify({
              key: KEY_NAME, algorithm: "ECDSA-P256-SHA256 (DER, base64)", payload: rec, canonical: canon,
              publicKey: key.publicKey, signatureBase64,
            }, null, 2),
          }],
        };
      } catch (e: any) {
        return { content: [{ type: "text", text: `receipt_sign failed: ${e?.message || e}` }] };
      }
    },
  });

  pi.registerTool({
    name: "receipt_verify",
    description: "Verify a receipt produced by receipt_sign against its payload and public key (spkiDerBase64). No device key needed — anyone holding the public key can check it.",
    parameters: Type.Object({
      receiptJson: Type.String({ description: "The exact JSON returned by receipt_sign" }),
    }),
    async execute(_id: string, params: any) {
      try {
        const r = JSON.parse(String(params.receiptJson || "{}"));
        if (!r.publicKey?.spkiDerBase64 || !r.signatureBase64 || r.canonical === undefined) {
          return { content: [{ type: "text", text: "receipt_verify: incomplete receipt (need publicKey.spkiDerBase64, canonical, signatureBase64)" }] };
        }
        // DER (SEQUENCE{INTEGER r, INTEGER s}) -> raw r||s (64 bytes) for WebCrypto ECDSA
        function derToRaw(der: Uint8Array): Uint8Array {
          let i = 0;
          if (der[i++] !== 0x30) throw new Error("bad DER");
          let len = der[i++]; if (len & 0x80) { const n = len & 0x7f; len = 0; for (let k = 0; k < n; k++) len = (len << 8) | der[i++]; }
          const out = new Uint8Array(64);
          for (let part = 0; part < 2; part++) {
            if (der[i++] !== 0x02) throw new Error("bad DER int");
            let l = der[i++]; if (l & 0x80) { const n = l & 0x7f; l = 0; for (let k = 0; k < n; k++) l = (l << 8) | der[i++]; }
            let bytes = der.slice(i, i + l); i += l;
            while (bytes.length > 32 && bytes[0] === 0) bytes = bytes.slice(1);
            out.set(bytes, part * 32 + (32 - bytes.length));
          }
          return out;
        }
        const subtle: any = (globalThis as any).crypto && (globalThis as any).crypto.subtle;
        if (!subtle) throw new Error("WebCrypto subtle unavailable in this runtime");
        const pubKey = await subtle.importKey("spki", Buffer.from(r.publicKey.spkiDerBase64, "base64"), { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
        const ok = await subtle.verify({ name: "ECDSA", hash: { name: "SHA-256" } }, pubKey, derToRaw(Buffer.from(r.signatureBase64, "base64")), Buffer.from(r.canonical, "utf8"));
        const canonNow = canonical(r.payload);
        const sameCanonical = canonNow === r.canonical;
        return { content: [{ type: "text", text: JSON.stringify({ valid: !!ok && sameCanonical, signatureValid: !!ok, payloadMatchesCanonical: sameCanonical }, null, 2) }] };
      } catch (e: any) {
        return { content: [{ type: "text", text: `receipt_verify failed: ${e?.message || e}` }] };
      }
    },
  });
}
