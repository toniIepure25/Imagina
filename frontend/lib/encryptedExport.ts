const ENVELOPE_VERSION = "imagina-encrypted-export-v1";
const PBKDF2_ITERATIONS = 600_000;
const MIN_ITERATIONS = 200_000;
const MAX_ITERATIONS = 1_000_000;
const MIN_PASSPHRASE_LENGTH = 12;
const MAX_CIPHERTEXT_CHARS = 24 * 1024 * 1024;

export interface EncryptedExportEnvelope {
  schema_version: typeof ENVELOPE_VERSION;
  algorithm: "AES-256-GCM";
  kdf: "PBKDF2-HMAC-SHA256";
  iterations: number;
  cipher: "AES-GCM";
  salt: string;
  iv: string;
  aad: string;
  ciphertext: string;
  created_at: string;
  note: string;
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function base64ToBytes(value: string): Uint8Array<ArrayBuffer> {
  const binary = atob(value);
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return bytes;
}

function copyBytes(source: Uint8Array): Uint8Array<ArrayBuffer> {
  const copy = new Uint8Array(new ArrayBuffer(source.byteLength));
  copy.set(source);
  return copy;
}

function requireSubtle(): SubtleCrypto {
  if (!globalThis.crypto?.subtle) {
    throw new Error("Web Crypto is unavailable; use a secure localhost context");
  }
  return globalThis.crypto.subtle;
}

function assertPassphrase(passphrase: string): void {
  if (passphrase.length < MIN_PASSPHRASE_LENGTH) {
    throw new Error(`passphrase must be at least ${MIN_PASSPHRASE_LENGTH} characters`);
  }
}

async function deriveKey(
  passphrase: string,
  salt: Uint8Array,
  iterations: number,
): Promise<CryptoKey> {
  const subtle = requireSubtle();
  const material = await subtle.importKey(
    "raw",
    new TextEncoder().encode(passphrase),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return subtle.deriveKey(
    { name: "PBKDF2", salt: copyBytes(salt), iterations, hash: "SHA-256" },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}

export async function encryptExport(
  value: unknown,
  passphrase: string,
): Promise<EncryptedExportEnvelope> {
  assertPassphrase(passphrase);
  const subtle = requireSubtle();
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const aad = new TextEncoder().encode(ENVELOPE_VERSION);
  const key = await deriveKey(passphrase, salt, PBKDF2_ITERATIONS);
  const plaintext = new TextEncoder().encode(JSON.stringify(value));
  const ciphertext = await subtle.encrypt(
    { name: "AES-GCM", iv: copyBytes(iv), additionalData: aad },
    key,
    plaintext,
  );
  return {
    schema_version: ENVELOPE_VERSION,
    algorithm: "AES-256-GCM",
    kdf: "PBKDF2-HMAC-SHA256",
    iterations: PBKDF2_ITERATIONS,
    cipher: "AES-GCM",
    salt: bytesToBase64(salt),
    iv: bytesToBase64(iv),
    aad: ENVELOPE_VERSION,
    ciphertext: bytesToBase64(new Uint8Array(ciphertext)),
    created_at: new Date().toISOString(),
    note: "Portable export encryption only. The local SQLite database remains unencrypted.",
  };
}

export async function decryptExport(
  envelope: EncryptedExportEnvelope,
  passphrase: string,
): Promise<unknown> {
  assertPassphrase(passphrase);
  if (envelope.schema_version !== ENVELOPE_VERSION) {
    throw new Error("unsupported encrypted export version");
  }
  if (envelope.aad !== ENVELOPE_VERSION) {
    throw new Error("encrypted export associated data does not match its version");
  }
  if (
    envelope.algorithm !== "AES-256-GCM" ||
    envelope.cipher !== "AES-GCM" ||
    envelope.kdf !== "PBKDF2-HMAC-SHA256"
  ) {
    throw new Error("unsupported encrypted export cipher or key derivation");
  }
  if (
    !Number.isInteger(envelope.iterations) ||
    envelope.iterations < MIN_ITERATIONS ||
    envelope.iterations > MAX_ITERATIONS
  ) {
    throw new Error("encrypted export iteration count is outside the supported range");
  }
  if (envelope.ciphertext.length > MAX_CIPHERTEXT_CHARS) {
    throw new Error("encrypted export ciphertext exceeds the supported size");
  }
  const salt = base64ToBytes(envelope.salt);
  const iv = base64ToBytes(envelope.iv);
  if (salt.byteLength < 16) {
    throw new Error("encrypted export salt is too short");
  }
  if (iv.byteLength !== 12) {
    throw new Error("encrypted export iv must be 12 bytes");
  }
  const subtle = requireSubtle();
  const key = await deriveKey(passphrase, salt, envelope.iterations);
  let plaintext: ArrayBuffer;
  try {
    plaintext = await subtle.decrypt(
      {
        name: "AES-GCM",
        iv: copyBytes(iv),
        additionalData: new TextEncoder().encode(envelope.aad),
      },
      key,
      base64ToBytes(envelope.ciphertext),
    );
  } catch {
    throw new Error("decryption failed; the passphrase or file is incorrect");
  }
  return JSON.parse(new TextDecoder().decode(plaintext));
}

export const ENCRYPTED_EXPORT_MIN_PASSPHRASE = MIN_PASSPHRASE_LENGTH;
