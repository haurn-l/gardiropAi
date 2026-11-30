const fs = require('node:fs/promises');
const path = require('node:path');
const { withAndroidManifest, withDangerousMod, withInfoPlist } = require('expo/config-plugins');

module.exports = function withApiNetwork(config) {
  const raw = process.env.EXPO_PUBLIC_API_URL;
  if (!raw) return config;
  const url = new URL(raw);
  if (url.protocol !== 'http:') return config;
  const host = url.hostname;
  if (!/^[a-z0-9.-]+$/i.test(host))
    throw new Error('Yerel HTTP sunucusu için bir IPv4 veya DNS adı kullan.');
  config = withAndroidManifest(config, (mod) => {
    mod.modResults.manifest.application[0].$['android:networkSecurityConfig'] = '@xml/wardrobe_network';
    return mod;
  });
  config = withDangerousMod(config, [
    'android',
    async (mod) => {
      const dir = path.join(mod.modRequest.platformProjectRoot, 'app/src/main/res/xml');
      await fs.mkdir(dir, { recursive: true });
      await fs.writeFile(
        path.join(dir, 'wardrobe_network.xml'),
        `<network-security-config>
  <base-config cleartextTrafficPermitted="false" />
  <domain-config cleartextTrafficPermitted="true"><domain includeSubdomains="false">${host}</domain></domain-config>
</network-security-config>\n`,
      );
      // Metro'nun emülatördeki geliştirme bağlantısı yalnızca debug paketinde açıktır.
      const debug = path.join(mod.modRequest.platformProjectRoot, 'app/src/debug/res/xml');
      await fs.mkdir(debug, { recursive: true });
      await fs.writeFile(
        path.join(debug, 'wardrobe_network.xml'),
        '<network-security-config><base-config cleartextTrafficPermitted="true" /></network-security-config>\n',
      );
      return mod;
    },
  ]);
  return withInfoPlist(config, (mod) => {
    const ats = mod.modResults.NSAppTransportSecurity ?? {};
    mod.modResults.NSLocalNetworkUsageDescription =
      'Gardırobuna erişmek için yerel ağdaki sunucuya bağlanır.';
    mod.modResults.NSAppTransportSecurity = {
      ...ats,
      NSAllowsLocalNetworking: true,
      NSExceptionDomains: {
        ...ats.NSExceptionDomains,
        [host]: { NSExceptionAllowsInsecureHTTPLoads: true },
      },
    };
    return mod;
  });
};
