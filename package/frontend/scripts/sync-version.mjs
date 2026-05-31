import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const frontendDir = path.resolve(__dirname, '..');
const packageDir = path.resolve(frontendDir, '..');
const versionFile = path.join(packageDir, 'version.json');
const packageJsonFile = path.join(frontendDir, 'package.json');

const versionMetadata = JSON.parse(fs.readFileSync(versionFile, 'utf8'));
const packageJson = JSON.parse(fs.readFileSync(packageJsonFile, 'utf8'));

if (packageJson.version !== versionMetadata.version) {
  packageJson.version = versionMetadata.version;
  fs.writeFileSync(packageJsonFile, `${JSON.stringify(packageJson, null, 2)}\n`, 'utf8');
  console.log(`Synced frontend package version to ${versionMetadata.version}`);
}
