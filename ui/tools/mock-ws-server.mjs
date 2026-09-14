// Local-only protocol-v2 fixture. Never connects to ROS or a vehicle.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { WebSocketServer, WebSocket } from 'ws';
import jpeg from 'jpeg-js';

const PORT = Number(process.env.MOCK_PORT || 8088);
const TOKEN = 'local-test-token-abcdefghijklmnopqrstuvwxyz';
const root = fileURLToPath(new URL('../out/', import.meta.url));
let pause = false, session = {recording:false}, started = Date.now();
const server = http.createServer((req,res) => {
  const json = (value) => {res.setHeader('Content-Type','application/json');res.end(JSON.stringify(value));};
  if(req.url === '/test/pause') {pause=!pause;return json({pause});}
  if(req.url === '/test/disconnect') {for(const ws of sockets.clients) ws.close();return json({ok:true});}
  if(req.url === '/test/clients') return json({clients:sockets.clients.size});
  if(req.url?.startsWith('/api/session/')) {
    if(req.headers['x-gateway-token'] !== TOKEN) {res.writeHead(401);res.end();return;}
    if(req.url.endsWith('/start')) {session={recording:true};started=Date.now();}
    if(req.url.endsWith('/stop')) session={recording:false};
    return json(session.recording ? {...session,elapsed_sec:(Date.now()-started)/1000} : session);
  }
  const url=new URL(req.url,'http://localhost');
  const file=path.resolve(root,'.'+decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname));
  if(!file.startsWith(path.resolve(root)+path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {res.writeHead(404);res.end();return;}
  res.setHeader('Content-Type',({'.html':'text/html','.js':'text/javascript','.css':'text/css','.woff2':'font/woff2','.png':'image/png','.ico':'image/x-icon'})[path.extname(file)] || 'application/octet-stream');
  fs.createReadStream(file).pipe(res);
});
const sockets=new WebSocketServer({server});
const image=Buffer.alloc(320*180*4);
for(let i=0;i<image.length;i+=4) {image[i]=60;image[i+1]=100+(i%100);image[i+2]=130;image[i+3]=255;}
const frame=jpeg.encode({width:320,height:180,data:image},60).data;
const route=(offset=0) => ({frame_id:'map',n:180,poses:Array.from({length:180},(_,i)=>({x:302000+i,y:4124000+offset+Math.sin(i/40)}))});
sockets.on('connection',(ws,req) => {
  if(!(req.headers['sec-websocket-protocol'] ?? '').split(',').map(s=>s.trim()).includes('auth.'+TOKEN)) {ws.close(1008);return;}
  let first=true;
  let echo=null;
  ws.on('message', data => {try {const ping=JSON.parse(data);if(ping.type==='ping')echo=ping.sent_ms;} catch {}});
  const latest={};
  const timer=setInterval(()=>{
    if(pause || ws.readyState!==WebSocket.OPEN)return;
    if(req.url==='/ws/camera') {ws.send(frame);return;}
    if(echo===null)return;
    const t=(Date.now()-started)/1000;
    const topics=[];
    const put=(topic,data,category='highway',ttl=1)=>{
      const env={topic,data,category,ttl,stamp:Date.now()/1000};topics.push(env);latest[topic]=env;
    };
    if(first) {
      put('/global_path1',route(),'paths',null);
      put('/global_path2',route(-3.5),'paths',null);
      for(let i=1;i<=4;i++)put(`/highway/lane${i}_centerline`,route(-(i-1)*3.5),'paths',null);
      first=false;
    }
    for(const [topic,value] of Object.entries({
      '/state':'highway','/moving_obs':'follow:70','/lattice/decision':'module=highway_adas valid=1',
      '/highway/region':'HW_MAIN','/highway/lane_change_state':'CHECK_GAP','/highway/current_lane':3,
      '/highway/target_lane':2,'/highway/longitudinal_mode':'FOLLOW','/highway/safety_action':'NONE',
      '/highway/front_gap':35,'/highway/rear_gap':48,'/highway/target_speed_kph':70,
      '/highway/diagnostics':'Waiting for rear TTC confirmation','/traffic_light_state':'go',
      '/lqr_debug/ego_speed_kph':68+Math.sin(t),'/lqr_debug/steer_cmd_deg':Math.sin(t)*2,
      '/cross_track_error':0.1,'/heading_error':0.01,'/lqr_debug/speed_preview_curvature':0.002,
    }))put(topic,{data:value});
    put('/highway/front_ttc',{data:null,nonfinite:'inf'});
    put('/highway/rear_ttc',{data:6,nonfinite:null});
    put('/selected_path',route(-7),'paths');
    put('/local_path1',route(-7),'paths');
    put('/odometry/filtered',{frame_id:'map',x:302020+t%50,y:4123993,yaw:0},'pose');
    put('/ctrl_cmd',{accel:0.1,brake:0,mode:1,steering_rad:0.1,velocity_kph:null},'control');
    put('/objects',{frame_id:'map',sensor_healthy:true,total:1,objects:[{id:0,class_name:'car',x:302060,y:4123993,predicted:false}]},'obstacles');
    ws.send(JSON.stringify({type:'batch',echo_ms:echo,topics,ages:Object.fromEntries(Object.keys(latest).map(k=>[k,0])),health:{ros_ready:true,topics:{},camera_age_sec:0}}));
  },200);
  ws.on('close',()=>clearInterval(timer));
});
server.listen(PORT,'127.0.0.1',()=>console.log(`LOCAL FIXTURE http://127.0.0.1:${PORT}\nToken: ${TOKEN}`));
