import { describe, expect, it } from "vitest";
import { hashPassword, checkPassword } from "@/lib/password";

describe("password", () => {
  it("accepts the right one, rejects others, and salts", async () => {
    const a = await hashPassword("correct horse battery"), b = await hashPassword("correct horse battery");
    expect(a).not.toBe(b); expect(await checkPassword("correct horse battery", a)).toBe(true); expect(await checkPassword("correct horse batterz", a)).toBe(false); expect(await checkPassword("x", "garbage")).toBe(false);
  });
});
