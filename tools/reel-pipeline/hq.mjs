// Mac side of the database: `staged <date>` prints yes/no for that day's Lebanese reel; `note <text>` queues a Telegram
// alert that the next publisher tick sends. No git. Database address: ~/agent-tools/.neon-vagent-url (never committed).
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { staged } from '../../functions/_watchdog.js';
import { queueNote } from '../../functions/_telegram.js';
import { AR } from '../../functions/_lang.js';
import * as b from '../../functions/_batch.js';

const env = { DATABASE_URL: readFileSync(homedir() + '/agent-tools/.neon-vagent-url', 'utf8').trim() };
const [cmd, arg] = process.argv.slice(2);
if (cmd === 'staged') console.log(await staged(env, arg, AR) ? 'yes' : 'no');
else if (cmd === 'note' && arg) await queueNote(env, arg);
else if (cmd === 'claim') console.log(await b.claim(env) ? 'yes' : 'no');
else if (cmd === 'done' && arg) await b.finish(env, arg);
else throw new Error('usage: node hq.mjs staged <yyyy-mm-dd> | note <text> | claim | done <text>');
