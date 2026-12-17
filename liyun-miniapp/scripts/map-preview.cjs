// Generate a network-free review copy of the actual rider map, with two fictional stops.
// Run from any directory with node liyun-miniapp/scripts/map-preview.cjs.
const fs = require('node:fs');
const path = require('node:path');
const { build } = require('esbuild');
const { parse, compileScript, compileStyle } = require('@vue/compiler-sfc');
const root = path.resolve(__dirname, '..');
const source = path.join(root, 'pages', 'liyun-work');
const output = path.resolve(root, '..', '澧沄臻品-骑手模拟地图.html');
const read = (p) => fs.readFileSync(p, 'utf8');
const svg = (file) =>
  'data:image/svg+xml;base64,' +
  fs.readFileSync(path.join(source, 'static', file)).toString('base64');
const css = new Map();
const inline = {
  name: 'local-rider-components',
  setup(builder) {
    builder.onLoad({ filter: /\.vue$/ }, ({ path: file }) => {
      const id = 'data-v-' + path.basename(file, '.vue').toLowerCase();
      // Only the preview's host tags, touch bindings and image paths need adapting to desktop HTML.
      const code = read(file)
        .replace(/<(\/?)view\b/g, '<$1div')
        .replace(/<(\/?)text\b/g, '<$1span')
        .replace(/<image\b/g, '<img')
        .replace(/@tap\b/g, '@click')
        .replace(/\.destination text\b/g, '.destination span')
        .replace(
          /src="\/pages\/liyun-work\/static\/([a-z]+\.svg)"/g,
          (_, f) => 'src="' + svg(f) + '"',
        )
        .replace('role="dialog" aria-modal="true"', 'role="region"');
      const { descriptor, errors } = parse(code, { filename: file });
      if (errors.length) throw errors[0];
      const script = compileScript(descriptor, {
        id,
        inlineTemplate: true,
        isProd: true,
        genDefaultAs: '__part',
      });
      css.set(
        id,
        descriptor.styles
          .map((style) => {
            const result = compileStyle({
              filename: file,
              source: style.content,
              id,
              scoped: true,
              isProd: true,
            });
            if (result.errors.length) throw result.errors[0];
            return result.code.replace(/(-?\d+(?:\.\d+)?)rpx/g, 'calc($1 * var(--unit))');
          })
          .join('\n'),
      );
      return {
        contents: script.content + '\n__part.__scopeId="' + id + '";export default __part;',
        loader: 'js',
      };
    });
  },
};
const start = `
import {createApp,ref,h} from 'vue';
import Preview from './RidePreview.vue';
import Sketch from './RouteSketch.vue';
import { makeTrip } from './trip.js';
const rows=[
  {id:'preview-1',community:'武陵源模拟社区',store:'澧沄社区送水点 2',address:{detail:'观音桥小区 5 栋 301'}},
  {id:'preview-2',community:'永定模拟社区',store:'澧沄社区送水点 1',address:{detail:'滨河公寓 1 栋 208'}},
];
const picked=ref(window.location.hash==='#yongding' ? 1 : 0),show=ref(true);
const icons={
  'arrow-up':'M12 20V4M5 11l7-7 7 7',
  'closeempty':'M5 5l14 14M19 5L5 19',
  'checkmarkempty':'M4 13l5 5L20 6'
};
const app=createApp({
  setup(){
    return ()=>{
      const row=rows[picked.value];
      return [
        h('section',{class:'choose'},[
          h('h1','骑手配送路线'),
          h('p','选择站点，点「开始模拟」体验 12 秒骑行。'),
          h('div',{class:'stops'},rows.map((station,i)=>h('button',{
            'aria-pressed':picked.value===i,
            onClick:()=>{picked.value=i;show.value=true},
          },[h('b','0'+(i+1)),h('span',station.community),h('i','›')]))),
        ]),
        h('section',{class:'phone'},[
          show.value ? h(Preview,{key:row.id,row,onClose:()=>show.value=false}):
            h('div',{class:'task'},[
              h('h2','配送任务'),
              h(Sketch,{trip:makeTrip(row.community)}),
              h('h3',row.community),
              h('p',row.address.detail),
              h('button',{onClick:()=>show.value=true},'模拟导航'),
            ])
        ])
      ];
    };
  },
});
app.component('uni-icons', {props:['type','color','size'],setup(props){
  return ()=>h('svg',{width:props.size,height:props.size,viewBox:'0 0 24 24','aria-hidden':'true'},
    [h('path',{d:icons[props.type],fill:'none',stroke:props.color,'stroke-width':2.4,'stroke-linecap':'round','stroke-linejoin':'round'})]);
}});
app.mount('#app');
window.addEventListener('keydown',event=>{if(event.key==='Escape')show.value=false});
`;
async function main() {
  const result = await build({
    stdin: { contents: start, resolveDir: source },
    platform: 'browser',
    bundle: true,
    write: false,
    format: 'iife',
    minify: true,
    plugins: [inline],
    define: {
      'process.env.NODE_ENV': '"production"',
      __VUE_OPTIONS_API__: 'true',
      __VUE_PROD_DEVTOOLS__: 'false',
      __VUE_PROD_HYDRATION_MISMATCH_DETAILS__: 'false',
    },
  });
  const host = read(path.join(__dirname, 'map-preview.html'));
  const license = read(path.join(root, 'node_modules/vue/LICENSE'));
  if (css.size !== 2) throw Error('Both rider map components are required');
  const script = result.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
  const html = host
    .replace('/*APP_STYLE*/', () => [...css.values()].join('\n'))
    .replace('/*APP_SCRIPT*/', () => '\n/* Vue · ' + license + ' */\n' + script);
  fs.writeFileSync(output, html, 'utf8');
  console.log(
    'Built offline Vue map from RidePreview and RouteSketch',
    Buffer.byteLength(html),
    'bytes',
  );
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
