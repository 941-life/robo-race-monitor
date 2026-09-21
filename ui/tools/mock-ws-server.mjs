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
const route=(offset=0) => ({frame_id:'utm',n:180,poses:Array.from({length:180},(_,i)=>({x:302000+i,y:4124000+offset+Math.sin(i/40)}))});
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
    const put=(topic,data,category='decision',ttl=2)=>{
      const env={topic,data,category,ttl,stamp:Date.now()/1000};topics.push(env);latest[topic]=env;
    };
    if(first) {
      put('/global_path1',route(),'paths',null);
      put('/global_path2',route(-3.5),'paths',null);
      put('/monitoring/gpp/path1_file',{data:'global_path1.txt'},'config',null);
      put('/monitoring/gpp/path2_file',{data:'global_path2.txt'},'config',null);
      put('/monitoring/gpp/region_id',{data:'TEST_REGION'},'config',null);
      put('/monitoring/gpp/frame_id',{data:'utm'},'config',null);
      first=false;
    }
    for(const [topic,value] of Object.entries({
      '/region':'STRAIGHT','/decision':'FOLLOW_PATH','/monitoring/gpp/region':'STRAIGHT',
      '/monitoring/gpp/decision':'PATH_1','/monitoring/gpp/estop_decision':'CLEAR',
      '/monitoring/gpp/current_path':1,'/monitoring/gpp/selected_path':1,
      '/monitoring/gpp/front_obstacle':false,'/monitoring/gpp/side_obstacle':false,
      '/monitoring/gpp/camera_stop_active':false,'/monitoring/gpp/lane_change_active':false,
      '/monitoring/gpp/curve_transition_active':false,'/monitoring/gpp/warning_hold_active':false,
      '/monitoring/gpp/obstacle_one_role':'NONE','/monitoring/gpp/obstacle_two_role':'NONE',
      '/monitoring/gpp/path1_valid':true,'/monitoring/gpp/path2_valid':true,
      '/monitoring/gpp/local_path1_points':180,'/monitoring/gpp/local_path2_points':180,
      '/monitoring/gpp/global_path1_points':180,'/monitoring/gpp/global_path2_points':180,
      '/monitoring/gpp/path1_nearest_distance':0.12,'/monitoring/gpp/path2_nearest_distance':3.4,
      '/monitoring/gpp/overlap_lock':false,'/monitoring/gpp/overlap_separation':3.5,
      '/target_vel':70,'/current_vel_print':68+Math.sin(t),'/steer_deg':Math.sin(t)*2,
      '/cross_track_error':0.1,'/heading_error':0.01,'/curvature':0.002,
      '/rmse':0.08,'/penalty':0,
    }))put(topic,{data:value});
    put('/monitoring/gpp/obstacle_one_position',{x:302060,y:4124000,z:0},'obstacles');
    put('/monitoring/gpp/obstacle_two_position',{x:302080,y:4123996,z:0},'obstacles');
    put('/monitoring/gpp/representative_obstacle_position',{x:302060,y:4124000,z:0},'obstacles');
    put('/selected_path',route(-7),'paths');
    put('/local_path1',route(-7),'paths');
    put('/local_path2',route(-10.5),'paths');
    put('/gps_utm_odom',{frame_id:'utm',x:302020+t%50,y:4123993,yaw:0},'pose',1);
    ws.send(JSON.stringify({type:'batch',echo_ms:echo,topics,ages:Object.fromEntries(Object.keys(latest).map(k=>[k,0])),health:{ros_ready:true,topics:{},camera_age_sec:0}}));
  },200);
  ws.on('close',()=>clearInterval(timer));
});
server.listen(PORT,'127.0.0.1',()=>console.log(`LOCAL FIXTURE http://127.0.0.1:${PORT}\nToken: ${TOKEN}`));
