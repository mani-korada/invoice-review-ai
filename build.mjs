import {cp,mkdir,readdir} from 'node:fs/promises';
await mkdir('dist/vendor',{recursive:true});
await cp('src','dist',{recursive:true});
for(const f of ['pdf.mjs','pdf.worker.mjs']) await cp('node_modules/pdfjs-dist/build/'+f,'dist/vendor/'+f);
for(const folder of ['standard_fonts','wasm','cmaps']) await cp('node_modules/pdfjs-dist/'+folder,'dist/vendor/'+folder,{recursive:true});
for(const f of ['tesseract.min.js','worker.min.js']) await cp('node_modules/tesseract.js/dist/'+f,'dist/vendor/'+f);
await mkdir('dist/vendor/core',{recursive:true});
for(const f of await readdir('node_modules/tesseract.js-core')) if(/lstm.*\.wasm(?:\.js)?$/.test(f)) await cp('node_modules/tesseract.js-core/'+f,'dist/vendor/core/'+f);
await cp('node_modules/@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz','dist/vendor/eng.traineddata.gz');
