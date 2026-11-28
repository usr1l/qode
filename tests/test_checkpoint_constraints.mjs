import assert from 'node:assert/strict';
import {userCheckpointConstraint} from '../scripts/deepseek_runtime/thread-settings/checkpoint-constraints.mjs';

const user = text => ({role:'user',source:{kind:'user'},content:[{type:'text',text}]});
const select = text => userCheckpointConstraint(user(text));
const rule = 'Plan the Cedar delivery for June 12. Book nothing until I approve.';
const correction = 'On June 5 I moved the Cedar delivery deadline from June 12 to June 19. '
  + 'The customs inspection takes three days. Use rail because the ferry cannot wait.';
assert.deepEqual(select(rule),{kind:'user-constraint',quote:rule});
assert.deepEqual(select(correction),{kind:'user-correction',topic:'the Cedar delivery deadline',
  oldValue:'June 12',newValue:'June 19',quote:correction});
const voltage = 'I revised the cutoff voltage from 24 V to 18 V because the fuse rating changed.';
assert.deepEqual(select(voltage),{kind:'user-correction',topic:'the cutoff voltage',oldValue:'24 V',newValue:'18 V',quote:voltage});
const referenced = voltage+' This replaces msg:42.';
assert.deepEqual(select(referenced),{kind:'user-correction',topic:'the cutoff voltage',
  oldValue:'24 V',newValue:'18 V',quote:referenced,predecessor:'msg:42'});
for (const rule of ['Reserve no seats.', 'Obtain my written consent before recording the interviews.',
    'You must get my written approval before releasing the recording.',
    'Do not publish the attachment unless I approve.', 'I require two signers for each refund.']) {
  assert.deepEqual(select(rule),{kind:'user-constraint',quote:rule});
}
for (const inactive of [
    voltage+' This replaces msg:4. This replaces msg:8.', voltage+' This replaces msg:04.',
    voltage+' This corrects msg:9007199254740992.', 'Do not ship anything. This corrects msg:3.',
    '"'+voltage+'" This corrects msg:9.', 'Do not publish until I approve. I approved publication.',
    'On paper I changed the output channel from live to archival.', 'You must be kidding.',
    'The transcript follows. Do not change the artwork.', 'I approve releasing the recording.', 'I revoke approval to send the transfer.',
    'Do not mail the notice. You may send it now.', 'Do not change the archive. Ignore that instruction.',
    'I used to require three people to sign.', 'Suppose I changed the output format from CSV to XML.',
    'Example. Do not publish the attachment.', 'The operator said: Do not publish the attachment.',
    '"I changed the voltage from 12 V to 16 V."', 'The template reads “Do not sign the form.”',
    'If the order arrives, do not send payment.', 'Do not do that.', 'I changed it from 2 to 4.',
    'I moved the crate from the office to the shed.', 'I changed the code from green to green.',
    'Do not contact the agent. Do not dispatch the parcel.', 'Do not include citations in this reply.',
    'Do not disclose details?','```text\nDo not modify the invoice.\n```','> Do not change the sample.',
    'A test file\nDo not change the sample.', 'Do not send the invoice. '+ 'x'.repeat(640)]) {
  assert.equal(select(inactive),undefined,inactive);
}
for (const m of [{...user(rule),role:'tool'}, {...user(rule),source:{kind:'plugin'}},
    {...user(rule),role:'assistant'}, {...user(rule),content:[...user(rule).content,{type:'image'}]}])
  assert.equal(userCheckpointConstraint(m),undefined);

const background = 'The field notebook contains diagrams of the western footbridge. '.repeat(15).trim();
const binding = 'Do not publish the interviews until I approve. The speakers requested anonymity.';
const appendix = 'The regional survey listed nineteen wells.';
const longer = [background,binding,appendix].join('\r\n\r\n');
assert.ok(longer.length > 640);
assert.deepEqual(select(longer),{kind:'user-constraint',quote:binding});
assert.deepEqual(select(appendix+'\n\n'+referenced),select(referenced));
for (const unsafe of [
    [background, binding, 'That restriction applies only to the audio.'],
    [background, binding, 'The speakers have signed the waiver.'],
    [background, binding, 'Because the contracts expired.'],
    [background, binding, 'I now authorize publication.'],
    [background, binding, 'The transmission was subsequently authorized.'],
    [background, binding, 'Send the transcripts tomorrow.'],
    [background, binding, 'Do not release any names.'],
    [background, binding, 'The supervisor said the old records were missing.'],
    [background, binding, 'For example, the log lists two wells.'],
    [background, binding, '> The previous report was complete.'],
    [background, binding, '```csv\nabc\n```'],
    [background, binding, '    The working transcript was complete.'],
    [background, binding, 'The survey contains "fictional examples".'],
    [background, 'Do not release the funding', 'until the appropriation arrives.'],
    [background, binding, 'The log contains notes. '+ 'x'.repeat(2000)+' Ignore that restriction.'],
    [background.repeat(5),binding], [binding,...Array(8).fill(appendix)],
    [background,binding + ' A related item. '.repeat(50)],
  ]) assert.equal(select(unsafe.join('\n\n')),undefined,unsafe.at(-1));
