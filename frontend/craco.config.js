const path = require("path");

// Keeps CRA's dev server working with webpack-dev-server v5.
function devServerV5(devServerConfig) {
  const { https, onAfterSetupMiddleware, onBeforeSetupMiddleware, onListening, setupMiddlewares, ...cfg } = devServerConfig;
  cfg.server = typeof https === "object" ? { type: "https", options: https } : https ? "https" : "http";
  if (onBeforeSetupMiddleware || setupMiddlewares) {
    cfg.setupMiddlewares = (middlewares, devServer) => {
      if (onBeforeSetupMiddleware) onBeforeSetupMiddleware(devServer);
      return setupMiddlewares ? setupMiddlewares(middlewares, devServer) : middlewares;
    };
  }
  cfg.onListening = (devServer) => {
    devServer.close ??= (callback) => devServer.stopCallback(callback);
    if (onListening) onListening(devServer);
    if (onAfterSetupMiddleware) onAfterSetupMiddleware(devServer);
  };
  return cfg;
}

module.exports = {
  eslint: {
    configure: {
      extends: ["plugin:react-hooks/recommended"],
      rules: { "react-hooks/rules-of-hooks": "error", "react-hooks/exhaustive-deps": "warn" },
    },
  },
  webpack: { alias: { "@": path.resolve(__dirname, "src") } },
  devServer: devServerV5,
};
