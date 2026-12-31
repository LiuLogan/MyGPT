'use strict';
// Only the host has the bearer token. Desktop receives a per-launch loopback URL.
const {WebSocket, WebSocketServer} = require('ws');
const {randomBytes} = require('node:crypto');
const {spawn} = require('node:child_process');
const {join} = require('node:path');
const {writeFileSync} = require('node:fs');
const {LAB_TOKEN, LAB_URL, ...env} = process.env;
const [exe, thread] = process.argv.slice(2);
const profile = join(env.LOCALAPPDATA, 'MyGPT', 'SharedDesktop');
const key = '/' + randomBytes(32).toString('hex');
let active = false;
const status = text => writeFileSync('.local/shared.status', text);
const gate = new WebSocketServer({
  host:'127.0.0.1', port:0, path:key, maxPayload:64*1024*1024,
  verifyClient: info => !active && !info.req.headers.origin && !info.req.headers['sec-websocket-origin']
});
process.stdin.resume();
process.stdin.on('end', () => process.exit());
gate.on('listening', () => {
  const args = ['--user-data-dir='+profile, '--no-first-run'];
  if(thread) args.push('codex://threads/'+thread);
  const gui = spawn(exe, args, {stdio:'ignore', env:{...env,
    CODEX_ELECTRON_USER_DATA_PATH:profile,
    CODEX_APP_SERVER_WS_URL:'ws://127.0.0.1:'+gate.address().port+key}});
  gui.once('error', () => {status('launch failed'); process.exit(1)});
  gui.once('exit', () => {status('closed'); process.exit()});
});
gate.on('connection', client => {
  active = true;
  const server = new WebSocket(LAB_URL, {
    headers:{Authorization:'Bearer '+LAB_TOKEN}, handshakeTimeout:5000, maxPayload:64*1024*1024
  });
  client.pause();
  client.on('message', data => {
    if(server.readyState === WebSocket.OPEN) server.send(data,{binary:false});
  });
  server.on('open', () => client.resume());
  server.once('message', () => status('connected'));
  server.on('message', data => {
    if(client.readyState === WebSocket.OPEN) client.send(data,{binary:false});
  });
  server.on('error', () => client.terminate());
  server.on('close', () => client.terminate());
  client.on('error', () => server.terminate());
  client.on('close', () => {active = false; server.terminate(); status('disconnected')});
});
