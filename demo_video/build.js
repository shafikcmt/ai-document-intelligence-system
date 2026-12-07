const { chromium } = require('playwright');
const path = require('path');
const scenes = [
  { id: 's01', kind: 'title', dur: 7,
    bn: 'এআই-পাওয়ার্ড ডকুমেন্ট ইন্টেলিজেন্স সিস্টেম', en: 'AI-Powered Document Intelligence System',
    sub: 'মোহাম্মদ শফিকুল ইসলাম · Care Guide — AI Engineer Assessment' },
  { id: 's01b', kind: 'tech', dur: 11, tag: 'টেকনোলজি স্ট্যাক',
    bn: 'পাইথন ও ফাস্ট এপিআই ব্যাকএন্ড, ওসিআর ও ডাটা প্রসেসিং, পোস্টগ্রেস ডাটাবেস, আর নেক্সট জেএস ফ্রন্টএন্ড।',
    cards: [['Backend','FastAPI · Python 3.12 · SQLAlchemy'],['Document processing','PyMuPDF · Tesseract OCR · Pillow'],
            ['Spreadsheets','pandas · openpyxl · xlrd'],['AI extraction','Claude API (optional) + rule-based fallback'],
            ['Database & search','PostgreSQL 16 · keyword + semantic search'],['Frontend','Next.js 14 · React 18'],
            ['Testing','pytest · 52 automated tests'],['Deployment','Docker Compose · db + backend + frontend']] },
  { id: 's01c', img: '18', dur: 11, tag: 'ডকার · Docker Compose',
    bn: 'একটি কমান্ডে, ডকার কম্পোজ দিয়ে ডাটাবেস, ব্যাকএন্ড আর ফ্রন্টএন্ড, তিনটি সার্ভিস একসাথে চালু হয়।' },
  { id: 's02', img: '11', dur: 9, tag: 'ড্যাশবোর্ড',
    bn: 'ইনভয়েস, স্ক্যান আর স্প্রেডশিট একসাথে আপলোড হয়, ব্যাকগ্রাউন্ডে প্রসেস হয়, আর লাইভ স্ট্যাটাস দেখা যায়।' },
  { id: 's03', img: '12', dur: 8, tag: 'আপলোড',
    bn: 'পিডিএফ, পিএনজি, জেপিজি, টিফ, এক্সেল আর সিএসভি, সব ধরনের ফাইল মিশিয়ে একসাথে দেওয়া যায়।' },
  { id: 's04', img: '13', dur: 9, tag: 'ডিজিটাল পিডিএফ',
    bn: 'ডিজিটাল পিডিএফ থেকে ইনভয়েস নম্বর, তারিখ, সরবরাহকারী, মোট অঙ্ক আর প্রতিটি লাইন আইটেম বের হয়।' },
  { id: 's05', img: '14', dur: 8, tag: 'স্প্রেডশিট',
    bn: 'এক্সেল ফাইলের সব শিট পড়ে একই কাঠামোতে ডাটা সাজানো হয়।' },
  { id: 's06', img: '15', dur: 9, tag: 'স্ক্যান করা পিডিএফ · ওসিআর',
    bn: 'স্ক্যান করা পিডিএফ আর ছবি ওসিআর দিয়ে পড়া হয়, আর কোন পদ্ধতিতে তথ্য এসেছে সেটাও দেখানো হয়।' },
  { id: 's07', img: '16', dur: 10, tag: 'ভ্যালিডেশন',
    bn: 'একই ইনভয়েস নম্বর আর সরবরাহকারী আবার এলে সিস্টেম ডুপ্লিকেট ধরে, লাল চিহ্ন দেয়, আর ম্যানুয়াল রিভিউয়ে পাঠায়।' },
  { id: 's08', kind: 'end', dur: 11,
    bn: 'তথ্য না পাওয়া গেলে সিস্টেম অনুমান করে না, ফাঁকা রাখে।',
    pts: ['৫২টি অটোমেটেড টেস্ট পাস করেছে', 'মূল্যায়নের ডাটাসেট সিনথেটিক, তাই বাস্তব নির্ভুলতা কম হবে', 'সোর্স কোড ও ডকুমেন্টেশন GitHub-এ: shafikcmt/ai-document-intelligence-system'] },
];
const techCss = `
.grid{position:absolute;top:150px;left:100px;right:100px;display:grid;grid-template-columns:1fr 1fr;gap:22px}
.card{background:rgba(255,255,255,.13);border:2px solid rgba(255,255,255,.25);border-radius:18px;padding:22px 28px}
.card b{display:block;font-family:'Noto Sans',sans-serif;font-size:26px;color:#a5b4fc;text-transform:uppercase;letter-spacing:.05em;margin-bottom:6px}
.card span{font-family:'Noto Sans',sans-serif;font-size:36px;font-weight:600}
`;
const css = `
*{box-sizing:border-box;margin:0}
body{width:1920px;height:1080px;font-family:'Noto Sans Bengali','Noto Sans',sans-serif;background:linear-gradient(135deg,#1e1b4b,#312e81 55%,#4f46e5);color:#fff;overflow:hidden}
.stage{position:absolute;left:0;right:0;top:0;bottom:0}
.tag{position:absolute;top:44px;left:70px;background:rgba(255,255,255,.16);padding:10px 26px;border-radius:99px;font-size:32px;font-weight:700}
.shot{position:absolute;top:120px;left:50%;transform:translateX(-50%);height:700px;border-radius:18px;box-shadow:0 30px 80px rgba(0,0,0,.5);border:6px solid rgba(255,255,255,.9);background:#fff}
.cap{position:absolute;left:0;right:0;bottom:0;height:200px;background:rgba(10,10,40,.82);display:flex;align-items:center;justify-content:center;padding:0 120px;text-align:center;font-size:48px;line-height:1.45;font-weight:600}
.title{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:26px;padding:0 140px}
.title h1{font-size:76px;line-height:1.3} .title h2{font-size:40px;font-weight:400;opacity:.85;font-family:'Noto Sans',sans-serif}
.title .sub{margin-top:30px;font-size:38px;background:rgba(255,255,255,.16);padding:14px 36px;border-radius:14px}
.end ul{list-style:none;padding:0;margin-top:20px;font-size:42px;line-height:1.9;text-align:left}
.end li:before{content:'✓ ';color:#86efac}
.end .gh{font-family:'Noto Sans',sans-serif;font-size:36px}
`;
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 } });
  for (const s of scenes) {
    let body;
    if (s.kind === 'title') body = `<div class="title"><h1>${s.bn}</h1><h2>${s.en}</h2><div class="sub">${s.sub}</div></div>`;
    else if (s.kind === 'end') body = `<div class="title end"><h1 style="font-size:64px">${s.bn}</h1><ul>${s.pts.map(x => `<li>${x.replace(/GitHub-এ: (.*)/, 'GitHub-এ: <span class="gh">$1</span>')}</li>`).join('')}</ul></div>`;
    else if (s.kind === 'tech') body = `<style>${techCss}</style><div class="tag">${s.tag}</div><div class="grid">${s.cards.map(c => `<div class="card"><b>${c[0]}</b><span>${c[1]}</span></div>`).join('')}</div><div class="cap">${s.bn}</div>`;
    else body = `<div class="tag">${s.tag}</div><img class="shot" src="data:image/png;base64,${require('fs').readFileSync(path.resolve('src', s.img + '.png')).toString('base64')}"><div class="cap">${s.bn}</div>`;
    await p.setContent(`<style>${css}</style><body><div class="stage">${body}</div></body>`);
    await p.waitForTimeout(400);
    await p.screenshot({ path: `slides/${s.id}.png` });
  }
  await b.close();
  require('fs').writeFileSync('slides/durations.json', JSON.stringify(scenes.map(s => [s.id, s.dur])));
})();
