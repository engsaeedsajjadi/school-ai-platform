/* Native modules have no JS side under Jest; these stand-ins keep the same contracts. */
// eslint-disable-next-line @typescript-eslint/no-require-imports -- jest.mock factories cannot use import
jest.mock("@react-native-async-storage/async-storage", () => require("@react-native-async-storage/async-storage/jest/async-storage-mock"));
// eslint-disable-next-line @typescript-eslint/no-require-imports -- as above
jest.mock("@react-native-community/netinfo", () => require("@react-native-community/netinfo/jest/netinfo-mock.js"));
jest.mock("expo-haptics", () => ({ selectionAsync: jest.fn(async () => undefined), ImpactFeedbackStyle: {}, impactAsync: jest.fn(async () => undefined) }));
jest.mock("expo-secure-store", () => {
  const data = new Map<string, string>();
  return {
    WHEN_UNLOCKED_THIS_DEVICE_ONLY: 6,
    getItemAsync: jest.fn(async (k: string) => data.get(k) ?? null),
    setItemAsync: jest.fn(async (k: string, v: string) => void data.set(k, v)),
    deleteItemAsync: jest.fn(async (k: string) => void data.delete(k)),
  };
});
