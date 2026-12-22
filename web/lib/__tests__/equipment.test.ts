import { checkMicrophone, isOnline } from "../equipment";

describe("checkMicrophone (T-FE-3)", () => {
  it("returns 'ok' and releases the track when access is granted", async () => {
    const stop = jest.fn();
    const mediaDevices = {
      getUserMedia: jest.fn(async () => ({ getTracks: () => [{ stop }] })),
    } as unknown as MediaDevices;
    expect(await checkMicrophone(mediaDevices)).toBe("ok");
    expect(stop).toHaveBeenCalledTimes(1);
  });

  it("returns 'blocked' when access is denied", async () => {
    const mediaDevices = {
      getUserMedia: jest.fn(async () => {
        throw new Error("NotAllowedError");
      }),
    } as unknown as MediaDevices;
    expect(await checkMicrophone(mediaDevices)).toBe("blocked");
  });

  it("returns 'blocked' when the API is unavailable", async () => {
    expect(await checkMicrophone(undefined)).toBe("blocked");
  });
});

describe("isOnline (T-FE-3)", () => {
  it("is true when navigator reports online", () => {
    expect(isOnline({ onLine: true })).toBe(true);
  });
  it("is false only when explicitly offline", () => {
    expect(isOnline({ onLine: false })).toBe(false);
  });
  it("assumes online when navigator is unavailable", () => {
    expect(isOnline(undefined)).toBe(true);
  });
});
