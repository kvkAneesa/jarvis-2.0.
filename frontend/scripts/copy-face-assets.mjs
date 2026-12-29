import {mkdirSync,readdirSync,copyFileSync} from 'node:fs';
const source = 'node_modules/@mediapipe/face_detection';
const dest = 'public/face-model';
mkdirSync(dest,{recursive:true});
for (const file of readdirSync(source)) if (/\.(wasm|js|data|tflite|binarypb)$/.test(file)) copyFileSync(source+'/'+file,dest+'/'+file);
