// Metro in a pnpm workspace: watch the shared packages and resolve through the hoisted store.
const path = require("node:path");
const { getDefaultConfig } = require("expo/metro-config");

const root = path.resolve(__dirname, "../..");
const config = getDefaultConfig(__dirname);
config.watchFolders = [path.join(root, "packages")];
config.resolver.nodeModulesPaths = [path.join(__dirname, "node_modules"), path.join(root, "node_modules")];
config.resolver.unstable_enableSymlinks = true;
module.exports = config;
