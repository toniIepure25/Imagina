// @vitest-environment node
import { describe, expect, it } from "vitest";

import {
  decryptExport,
  encryptExport,
  ENCRYPTED_EXPORT_MIN_PASSPHRASE,
} from "@/lib/encryptedExport";

const passphrase = "correct horse battery staple";

describe("encrypted portable export", () => {
  it("round-trips an export without exposing plaintext", async () => {
    const payload = {
      schema_version: "imagina-local-export-v1",
      counts: { sessions: 2 },
      nested: { note: "private local record" },
    };
    const envelope = await encryptExport(payload, passphrase);
    expect(envelope.schema_version).toBe("imagina-encrypted-export-v1");
    expect(envelope.algorithm).toBe("AES-256-GCM");
    expect(envelope.kdf).toBe("PBKDF2-HMAC-SHA256");
    expect(envelope.iterations).toBe(600_000);
    expect(envelope.ciphertext).not.toContain("private local record");
    expect(envelope.ciphertext).not.toContain("sessions");
    expect(await decryptExport(envelope, passphrase)).toEqual(payload);
  });

  it("rejects a wrong passphrase and a modified envelope", async () => {
    const envelope = await encryptExport({ ok: true }, passphrase);
    await expect(decryptExport(envelope, "another long passphrase")).rejects.toThrow(
      /decryption failed/,
    );
    const modified = {
      ...envelope,
      ciphertext: `${envelope.ciphertext.slice(0, -4)}AAAA`,
    };
    await expect(decryptExport(modified, passphrase)).rejects.toThrow(/decryption failed/);
    await expect(
      decryptExport({ ...envelope, aad: "another-version" }, passphrase),
    ).rejects.toThrow(/associated data/);
  });

  it("rejects unbounded or malformed envelope parameters before deriving a key", async () => {
    const envelope = await encryptExport({ ok: true }, passphrase);
    await expect(
      decryptExport({ ...envelope, iterations: 5_000_000_000 }, passphrase),
    ).rejects.toThrow(/iteration count/);
    await expect(
      decryptExport({ ...envelope, iterations: 1 }, passphrase),
    ).rejects.toThrow(/iteration count/);
    await expect(
      decryptExport({ ...envelope, salt: "AAAA" }, passphrase),
    ).rejects.toThrow(/salt/);
    await expect(
      decryptExport({ ...envelope, iv: "AAAA" }, passphrase),
    ).rejects.toThrow(/iv/);
    await expect(
      decryptExport(
        { ...envelope, algorithm: "AES-128-GCM" } as unknown as typeof envelope,
        passphrase,
      ),
    ).rejects.toThrow(/cipher/);
  });

  it("requires a minimum passphrase length", async () => {
    await expect(encryptExport({ ok: true }, "short")).rejects.toThrow(
      new RegExp(String(ENCRYPTED_EXPORT_MIN_PASSPHRASE)),
    );
  });
});
