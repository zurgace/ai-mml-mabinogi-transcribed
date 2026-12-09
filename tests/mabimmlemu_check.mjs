// Prints what MabiMmlEmu's reader (logue's @logue/smfplayer, MIT) reads from an .mmi file or from
// game MML, for test_mabimmlemu.py. Install it first: npm install --prefix tests
//   node mabimmlemu_check.mjs mmi FILE   every part of the first track of a score
//   node mabimmlemu_check.mjs game MML   one MML@...; text as pasted into the game
import { readFileSync } from 'node:fs';
import smf from '@logue/smfplayer';

const START = 386; // smfplayer starts every part this many ticks in
const [mode, arg] = process.argv.slice(2);
let mml = arg;
if (mode === 'mmi') {
  const score = new smf.MabiMmlParser.MabiIcco(readFileSync(arg));
  score.parseHeader(); // reads the file into score.input, one entry per track
  mml = score.input[0].mml;
}
mml.split(',').forEach((text, part) => { // split the way its .mmi reader splits a track
  let on = null;
  for (const e of new smf.PSGConverter({ timeDivision: 96, timeOffset: START, mml: text }).events) {
    if (e.subtype === 'SetTempo') console.log('tempo', e.time - START, Math.round(6e7 / e.data[0]));
    else if (e.subtype === 'NoteOn') on = e;
    else if (e.subtype === 'NoteOff') // it ends each note 2 ticks early, to part it from the next
      console.log('note', part, on.time - START, e.time + 2 - START, on.parameter1, on.parameter2 / 7);
  }
});
