// Explicit one-time native LM Studio configuration. Never loads a model.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {parseDocument} from 'yaml';

const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const root = path.resolve(input.models_dir), backupRoot = path.resolve(input.backup_dir);
const realRoot = fs.realpathSync(root);
if (backupRoot === root || backupRoot.startsWith(root + path.sep)) throw Error('Backups must be outside the models directory');
fs.mkdirSync(backupRoot, {recursive: true, mode: 0o700});
for (const preset of input.presets) {
  if (!/^[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+$/.test(preset.key)) throw Error('Invalid preset key');
  const target = path.resolve(root, preset.key, 'model.yaml');
  if (!target.startsWith(root + path.sep)) throw Error('Preset escaped models directory');
  let ancestor = path.dirname(target);
  while (!fs.existsSync(ancestor)) ancestor = path.dirname(ancestor);
  const realAncestor = fs.realpathSync(ancestor);
  if (realAncestor !== realRoot && !realAncestor.startsWith(realRoot + path.sep)) throw Error('Preset parent escapes models directory');
  if (fs.existsSync(target) && fs.lstatSync(target).isSymbolicLink()) throw Error('Preserve the existing descriptor symlink');
  const original = fs.existsSync(target) ? fs.readFileSync(target, 'utf8') : null;
  const document = parseDocument(original || '');
  if (document.errors.length) throw Error('Existing descriptor is invalid YAML; preserved');
  if (original && document.get('model') !== preset.key) throw Error('Descriptor identity conflict; preserved');
  if (original && String(document.get('base')) !== preset.base) throw Error('Descriptor base conflict; preserved');
  document.set('model', preset.key); document.set('base', preset.base);
  if (!document.has('metadataOverrides')) document.set('metadataOverrides', {});
  const fields = document.getIn(['config', 'load', 'fields'])?.toJSON() || [];
  const owned = new Set(input.fields.map(field => field.key));
  document.setIn(['config', 'load', 'fields'], [...fields.filter(field => !owned.has(field.key)), ...input.fields]);
  if (!original && preset.custom_fields) document.set('customFields', preset.custom_fields);
  const output = document.toString();
  if (output === original) { console.log('Unchanged ' + preset.key); continue; }
  if (original) {
    const name = crypto.createHash('sha256').update(preset.key + original).digest('hex');
    const backup = path.join(backupRoot, name + '.yaml');
    if (!fs.existsSync(backup)) fs.writeFileSync(backup, original, {mode: 0o600});
  }
  fs.mkdirSync(path.dirname(target), {recursive: true});
  fs.writeFileSync(target + '.new', output, {mode: 0o600});
  fs.renameSync(target + '.new', target);
  console.log('Configured native preset ' + preset.key);
}
