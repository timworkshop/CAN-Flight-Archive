const MODEL="@cf/zai-org/glm-4.7-flash";
const DATA_URL="https://raw.githubusercontent.com/timworkshop/CAN-Flight-Archive/main/web-data/latest.json";
const HISTORY_MANIFEST_URL="https://raw.githubusercontent.com/timworkshop/CAN-Flight-Archive/rolling-24h-arrival-archive/rolling-archive/history-arrivals.json";
const HISTORY_BASE="https://raw.githubusercontent.com/timworkshop/CAN-Flight-Archive/rolling-24h-arrival-archive/rolling-archive/";
const VERSION="0.3.0";
const AIRLINES=[
 {key:"MU",name:"中国东方航空",iata:"MU",icao:"CES",aliases:["东方航空","中国东方航空","东航","China Eastern","China Eastern Airlines","China Eastern Airlines Cargo"]},
 {key:"CZ",name:"中国南方航空",iata:"CZ",icao:"CSN",aliases:["南方航空","中国南方航空","南航","China Southern","China Southern Airlines","China Southern Cargo"]},
 {key:"CA",name:"中国国际航空",iata:"CA",icao:"CCA",aliases:["中国国航","国航","中国国际航空","Air China","Air China Cargo"]},
 {key:"3U",name:"四川航空",iata:"3U",icao:"CSC",aliases:["四川航空","川航","Sichuan Airlines"]},
 {key:"HU",name:"海南航空",iata:"HU",icao:"CHH",aliases:["海南航空","海航","Hainan Airlines"]},
 {key:"ZH",name:"深圳航空",iata:"ZH",icao:"CSZ",aliases:["深圳航空","深航","Shenzhen Airlines"]},
 {key:"MF",name:"厦门航空",iata:"MF",icao:"CXA",aliases:["厦门航空","厦航","Xiamen Airlines"]},
 {key:"SC",name:"山东航空",iata:"SC",icao:"CDG",aliases:["山东航空","山航","Shandong Airlines"]},
 {key:"FM",name:"上海航空",iata:"FM",icao:"CSH",aliases:["上海航空","上航","Shanghai Airlines"]},
 {key:"HO",name:"吉祥航空",iata:"HO",icao:"DKH",aliases:["吉祥航空","Juneyao Airlines"]},
 {key:"9C",name:"春秋航空",iata:"9C",icao:"CQH",aliases:["春秋航空","Spring Airlines"]},
 {key:"KN",name:"中国联合航空",iata:"KN",icao:"CUA",aliases:["中国联合航空","中联航","China United Airlines"]},
 {key:"TV",name:"西藏航空",iata:"TV",icao:"TBA",aliases:["西藏航空","Tibet Airlines"]},
 {key:"EU",name:"成都航空",iata:"EU",icao:"UEA",aliases:["成都航空","Chengdu Airlines"]},
 {key:"GJ",name:"长龙航空",iata:"GJ",icao:"CDC",aliases:["长龙航空","Loong Air"]},
 {key:"8L",name:"祥鹏航空",iata:"8L",icao:"LKE",aliases:["祥鹏航空","Lucky Air"]},
 {key:"BK",name:"奥凯航空",iata:"BK",icao:"OKA",aliases:["奥凯航空","Okay Airways"]},
 {key:"QW",name:"青岛航空",iata:"QW",icao:"QDA",aliases:["青岛航空","Qingdao Airlines"]},
 {key:"GT",name:"桂林航空",iata:"GT",icao:"CGH",aliases:["桂林航空","Guilin Airlines"]},
 {key:"DZ",name:"东海航空",iata:"DZ",icao:"EPA",aliases:["东海航空","Donghai Airlines"]},
 {key:"Y8",name:"扬子江航空",iata:"Y8",icao:"YZR",aliases:["扬子江航空","Yangtze River Airlines"]},
 {key:"KJ",name:"龙江航空",iata:"KJ",icao:"SNG",aliases:["龙江航空","Longjiang Airlines"]},
 {key:"KN",name:"中国联合航空",iata:"KN",icao:"CUA",aliases:["China United Airlines"]},
 {key:"CX",name:"国泰航空",iata:"CX",icao:"CPA",aliases:["国泰航空","国泰","Cathay Pacific"]},
 {key:"BR",name:"长荣航空",iata:"BR",icao:"EVA",aliases:["长荣航空","EVA Air"]},
 {key:"CI",name:"中华航空",iata:"CI",icao:"CAL",aliases:["中华航空","China Airlines","China Airlines Cargo"]},
 {key:"JL",name:"日本航空",iata:"JL",icao:"JAL",aliases:["日本航空","日航","Japan Airlines"]},
 {key:"NH",name:"全日本空输",iata:"NH",icao:"ANA",aliases:["全日空","全日本空输","All Nippon Airways","ANA"]},
 {key:"KE",name:"大韩航空",iata:"KE",icao:"KAL",aliases:["大韩航空","Korean Air"]},
 {key:"OZ",name:"韩亚航空",iata:"OZ",icao:"AAR",aliases:["韩亚航空","Asiana Airlines"]},
 {key:"SQ",name:"新加坡航空",iata:"SQ",icao:"SIA",aliases:["新加坡航空","Singapore Airlines"]},
 {key:"TG",name:"泰国国际航空",iata:"TG",icao:"THA",aliases:["泰国航空","泰国国际航空","Thai Airways"]},
 {key:"MH",name:"马来西亚航空",iata:"MH",icao:"MAS",aliases:["马来西亚航空","Malaysia Airlines"]},
 {key:"VN",name:"越南航空",iata:"VN",icao:"HVN",aliases:["越南航空","Vietnam Airlines"]},
 {key:"EK",name:"阿联酋航空",iata:"EK",icao:"UAE",aliases:["阿联酋航空","Emirates"]},
 {key:"QR",name:"卡塔尔航空",iata:"QR",icao:"QTR",aliases:["卡塔尔航空","Qatar Airways"]},
 {key:"EY",name:"阿提哈德航空",iata:"EY",icao:"ETD",aliases:["阿提哈德航空","Etihad Airways"]},
 {key:"TK",name:"土耳其航空",iata:"TK",icao:"THY",aliases:["土耳其航空","Turkish Airlines"]},
 {key:"LH",name:"汉莎航空",iata:"LH",icao:"DLH",aliases:["汉莎航空","Lufthansa"]},
 {key:"AF",name:"法国航空",iata:"AF",icao:"AFR",aliases:["法国航空","Air France"]},
 {key:"KL",name:"荷兰皇家航空",iata:"KL",icao:"KLM",aliases:["荷兰皇家航空","荷航","KLM","KLM Royal Dutch Airlines"]},
 {key:"BA",name:"英国航空",iata:"BA",icao:"BAW",aliases:["英国航空","British Airways"]},
 {key:"QF",name:"澳洲航空",iata:"QF",icao:"QFA",aliases:["澳洲航空","Qantas"]},
 {key:"UA",name:"美国联合航空",iata:"UA",icao:"UAL",aliases:["美国联合航空","联合航空","United Airlines"]},
 {key:"AA",name:"美国航空",iata:"AA",icao:"AAL",aliases:["美国航空","American Airlines"]},
 {key:"DL",name:"达美航空",iata:"DL",icao:"DAL",aliases:["达美航空","Delta Air Lines","Delta Airlines"]},
 {key:"UPS",name:"UPS航空",iata:"5X",icao:"UPS",aliases:["UPS航空","UPS Airlines"]},
 {key:"FX",name:"联邦快递航空",iata:"FX",icao:"FDX",aliases:["联邦快递","联邦快递航空","FedEx","FedEx Express"]},
 {key:"O3",name:"顺丰航空",iata:"O3",icao:"CSS",aliases:["顺丰","顺丰航空","SF Airlines","Shun Feng Airlines"]},
 {key:"5Y",name:"亚特拉斯航空",iata:"5Y",icao:"GTI",aliases:["亚特拉斯航空","Atlas Air"]}
];
function norm(s){return String(s||"").trim().toLowerCase().replace(/[\s._-]+/g,"");}
function airlineFor(r){
 const name=norm(r.airline),iata=norm(r.airline_iata),icao=norm(r.airline_icao);
 return AIRLINES.find(a=>[a.iata,a.icao].some(x=>norm(x)===iata||norm(x)===icao)||a.aliases.some(x=>name.includes(norm(x))))||null;
}
function airlineQueryMatch(r,q){
 if(!q)return true;
 const query=norm(q),mapped=AIRLINES.find(a=>[a.iata,a.icao].some(x=>norm(x)===query)||a.aliases.some(x=>norm(x)===query)||norm(a.name)===query);
 if(mapped){const own=airlineFor(r);return !!own&&own.key===mapped.key || norm(r.airline_iata)===norm(mapped.iata)||norm(r.airline_icao)===norm(mapped.icao)||String(r.flight_number||"").toUpperCase().startsWith(mapped.iata);}
 return [r.airline,r.airline_iata,r.airline_icao].some(v=>norm(v).includes(query));
}

let cached=null,cachedAt=0;
const windows=new Map();
const SYSTEM=[
"你是 CAN 航班档案智能分析助手，只能依据工具返回的航班档案数据回答。",
"数据来源是广州白云机场 CAN 的 FR24 到达航班时刻表快照，不等同于机场全部实际起降记录。",
"classification=unknown 表示无法可靠分类，绝不能擅自称为客运或货运；cargo 也只是采集程序依据机型标记的类别。",
"航空公司查询必须优先使用程序统一映射表，支持中文名、英文名、IATA二字码和ICAO三字码；不要只针对个别航空公司硬编码。映射未覆盖时如实说明未识别，不可猜测。原始航空公司名称应保留，规范名称仅用于匹配和汇总。",
"没有检索到记录时明确说明，不得编造航班号、航空公司、时间、数量或趋势。",
"当前数据同时包含最新快照和 FR24 历史回滚归档。涉及历史日期、历史航班和跨日统计时，必须调用历史工具；只能依据已归档日期的每日明细回答。必须检查 coverage：partial 是部分覆盖，不能称为完整全天；未收录日期不能推断。历史归档不提供可靠客货分类，不得把缺失分类推断为客运或货运。",
"时间按 Asia/Shanghai（北京时间）解释。缺失字段必须说明。",
"回答中文，先给结论，再列关键依据，区分数据事实与解释。",
"凡是用户询问“今天截至某时”“今天到几点”“某日某时段有多少航班到港”等按时间范围统计的问题，必须调用 count_arrivals_by_time，不能只调用 search_flights 或 get_overview。默认同时报告计划到港数量和实际到港数量；用户明确说“实际落地”时重点报告实际到港数量。日期按北京时间解释。若历史覆盖区间未覆盖完整查询时段，必须明确报告已记录数量和覆盖截止时间，不能将已记录数量冒充完整总数，也不能因最新快照没有早时段记录而回答0。"
].join("\\n");
const TOOLS=[
{type:"function",function:{name:"get_overview",description:"读取当前最新 CAN 到达航班快照的统计概览、航空公司和出发地分布。",parameters:{type:"object",properties:{},additionalProperties:false}}},
{type:"function",function:{name:"search_flights",description:"按航班号、航空公司中文名/英文名/IATA二字码/ICAO三字码（统一映射表匹配）、出发地、机型名称/ICAO机型代码、注册号或状态筛选当前快照。航空公司通过统一代码—名称映射表识别，支持中文简称、中文全称、英文名称、IATA二字码及ICAO三字码；未收录代码不猜测。波音747可匹配B744等747家族机型代码。至少提供一个条件。",parameters:{type:"object",properties:{flight_number:{type:"string"},airline:{type:"string"},origin:{type:"string"},aircraft:{type:"string"},registration:{type:"string"},status:{type:"string"},limit:{type:"integer"}},additionalProperties:false}}},
{type:"function",function:{name:"group_flights",description:"按航空公司、出发地、机型、分类或状态统计当前快照中的航班数量。",parameters:{type:"object",properties:{dimension:{type:"string",enum:["airline","origin","aircraft","classification","status"]},limit:{type:"integer"}},required:["dimension"],additionalProperties:false}}},
{type:"function",function:{name:"get_history_overview",description:"读取 FR24 历史回滚归档索引，查看可用日期、覆盖完整性和记录数。",parameters:{type:"object",properties:{},additionalProperties:false}}},
{type:"function",function:{name:"search_history_flights",description:"检索 FR24 历史回滚每日档案。必须给 start_date 和 end_date（YYYY-MM-DD）；可按航班号、航空公司中文/英文名/IATA/ICAO代码、出发地、机型、注册号筛选。",parameters:{type:"object",properties:{start_date:{type:"string"},end_date:{type:"string"},flight_number:{type:"string"},airline:{type:"string"},origin:{type:"string"},aircraft:{type:"string"},registration:{type:"string"},limit:{type:"integer"}},required:["start_date","end_date"],additionalProperties:false}}},
{type:"function",function:{name:"group_history_flights",description:"对 FR24 历史归档指定日期范围按航空公司、出发地或机型分组统计。",parameters:{type:"object",properties:{start_date:{type:"string"},end_date:{type:"string"},dimension:{type:"string",enum:["airline","origin","aircraft"]},limit:{type:"integer"}},required:["start_date","end_date","dimension"],additionalProperties:false}}},
{type:"function",function:{name:"compare_history_days",description:"比较最多7个已归档日期的航班记录量、航空公司和出发地分布。必须提供 dates 数组，日期格式 YYYY-MM-DD。报告每一天coverage，partial不能当作完整全天。",parameters:{type:"object",properties:{dates:{type:"array",items:{type:"string"},minItems:1,maxItems:7}},required:["dates"],additionalProperties:false}}},
{type:"function",function:{name:"count_arrivals_by_time",description:"按北京时间统计指定日期某个时间范围内的计划到港数量和实际到港数量。适用于“今天到下午6点”“截至18:00”“18:00至20:00”等时间范围问题。必须调用历史归档，不得用最新快照代替。返回历史覆盖区间及是否完整；覆盖不完整时只能报告已记录数量，不能声称是完整总数。",parameters:{type:"object",properties:{date:{type:"string",description:"日期 YYYY-MM-DD"},start_time:{type:"string",description:"开始时间 HH:mm，默认00:00"},end_time:{type:"string",description:"结束时间 HH:mm"},},required:["date","end_time"],additionalProperties:false}}}
];
function json(x,s=200){return new Response(JSON.stringify(x),{status:s,headers:{"content-type":"application/json; charset=utf-8","cache-control":"no-store"}});}
function eq(a,b){if(typeof a!=="string"||typeof b!=="string"||a.length!==b.length)return false;let n=0;for(let i=0;i<a.length;i++)n|=a.charCodeAt(i)^b.charCodeAt(i);return n===0;}
function allow(ip){const now=Date.now(),old=(windows.get(ip)||[]).filter(t=>now-t<60000);if(old.length>=12)return false;old.push(now);windows.set(ip,old);return true;}
async function load(){
 if(cached&&Date.now()-cachedAt<60000)return cached;
 const r=await fetch(DATA_URL,{headers:{accept:"application/json"},cf:{cacheTtl:60,cacheEverything:true}});
 if(!r.ok)throw new Error("航班数据源 HTTP "+r.status);
 const d=await r.json();if(!d||d.airport!=="CAN"||!Array.isArray(d.records))throw new Error("最新快照结构不符合预期");
 cached=d;cachedAt=Date.now();return d;
}
let historyManifestCache=null,historyManifestAt=0;
const historyDayCache=new Map();
const historyDayMeta=new Map();
async function loadHistoryManifest(){
 if(historyManifestCache&&Date.now()-historyManifestAt<300000)return historyManifestCache;
 const r=await fetch(HISTORY_MANIFEST_URL,{headers:{accept:"application/json"},cf:{cacheTtl:300,cacheEverything:true}});
 if(!r.ok)throw new Error("历史归档索引 HTTP "+r.status);
 const m=await r.json();if(!m||m.airport!=="CAN"||!Array.isArray(m.days))throw new Error("历史归档索引结构不符合预期");
 historyManifestCache=m;historyManifestAt=Date.now();return m;
}
function validDate(s){return typeof s==="string"&&s.length===10&&s[4]==="-"&&s[7]==="-"&&s.slice(0,4).split("").every(c=>c>="0"&&c<="9")&&s.slice(5,7).split("").every(c=>c>="0"&&c<="9")&&s.slice(8).split("").every(c=>c>="0"&&c<="9")&&!Number.isNaN(Date.parse(s+"T00:00:00Z"))&&new Date(s+"T00:00:00Z").toISOString().slice(0,10)===s;}
async function loadHistoryDay(day){
 if(historyDayCache.has(day.date))return historyDayCache.get(day.date);
 const path=String(day.file||""),expected="arrivals/"+day.date.slice(0,4)+"/"+day.date.slice(5,7)+"/"+day.date+".json";
 if(path!==expected)throw new Error("历史归档文件路径不合法");
 const r=await fetch(HISTORY_BASE+path,{headers:{accept:"application/json"},cf:{cacheTtl:300,cacheEverything:true}});
 if(!r.ok)throw new Error("历史日期 "+day.date+" 数据 HTTP "+r.status);
 const d=await r.json();if(!d||d.airport!=="CAN"||!d.records||typeof d.records!=="object")throw new Error("历史日期 "+day.date+" 数据结构异常");
 historyDayMeta.set(day.date,{coverage:d.coverage||day.coverage,coverage_intervals:Array.isArray(d.coverage_intervals)?d.coverage_intervals:[],record_count:d.record_count,first_capture_at:d.first_capture_at});
 const rows=Object.values(d.records).map(x=>historyRow(x,day)).filter(x=>x.flight_number||x.fr24_id);
 historyDayCache.set(day.date,rows);if(historyDayCache.size>20)historyDayCache.delete(historyDayCache.keys().next().value);return rows;
}
function historyRow(x,day){
 const b={flight_number:x.flight_number||x.callsign||"",callsign:x.callsign||"",airline:x.airline_name||"",airline_iata:x.airline_iata||"",airline_icao:x.airline_icao||"",origin_code:x.origin_iata||"",origin_icao:x.origin_icao||"",origin_name:"",aircraft:x.aircraft_model||"",aircraft_code:"",registration:x.registration||"",classification:"unknown",status:x.status||"",scheduled_arrival_unix:x.scheduled_arrival_unix||null,actual_arrival_unix:x.actual_arrival_unix||null,scheduled_arrival_beijing:x.scheduled_arrival_unix?new Date(x.scheduled_arrival_unix*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false}):null,actual_arrival_beijing:x.actual_arrival_unix?new Date(x.actual_arrival_unix*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false}):null,fr24_id:x.fr24_id||"",date:day.date,coverage:day.coverage};
 const mapped=airlineFor(b);return {...b,airline_key:mapped?mapped.key:"",airline_canonical:mapped?mapped.name:b.airline};
}
async function historyDaysInRange(start,end){
 if(!validDate(start)||!validDate(end)||start>end)return {error:"日期范围无效，请使用 YYYY-MM-DD，且开始日期不能晚于结束日期。"};
 const span=(Date.parse(end+"T00:00:00Z")-Date.parse(start+"T00:00:00Z"))/86400000+1;if(span>31)return {error:"单次历史查询最多跨31个自然日，请缩小日期范围。"};
 const manifest=await loadHistoryManifest(),available=manifest.days.filter(x=>x.date>=start&&x.date<=end),rows=[];
 for(const day of available)rows.push(...(await loadHistoryDay(day)));
 return {manifest,days:available,rows,missing_dates:span-available.length};
}
function historyOverview(m){return {airport:m.airport,timezone:m.timezone,last_updated:m.last_updated,total_records:m.total_records,available_days:m.days.length,days:m.days.map(x=>({date:x.date,coverage:x.coverage,record_count:x.record_count,first_capture_at:x.first_capture_at})),note:"仅包含索引列出的日期；partial 表示部分覆盖，不能视为完整全天。"};}
function row(item){
 const f=item&&item.flight||{},d=f.flight||{},id=d.identification||{},a=d.airport||{},o=a.origin||{},ac=d.aircraft||{},m=ac.model||{},sc=d.time&&d.time.scheduled||{},rt=d.time&&d.time.real||{},st=d.status||{};
 const airline=d.airline||d.owner||{},code=airline.code||{},sa=sc.arrival||null,ra=rt.arrival||null;
 const base={flight_number:id.number&&id.number.default||id.callsign||f.callsign||"",callsign:id.callsign||f.callsign||"",airline:airline.name||"",airline_iata:code.iata||"",airline_icao:code.icao||"",origin_code:o.code&&o.code.iata||"",origin_name:o.name||"",aircraft:m.text||m.code||"",aircraft_code:m.code||"",registration:ac.registration||"",classification:item.classification||"unknown",status:st.text||st.generic&&st.generic.status&&st.generic.status.text||"",scheduled_arrival_unix:sa,actual_arrival_unix:ra,scheduled_arrival_beijing:sa?new Date(sa*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false}):null,actual_arrival_beijing:ra?new Date(ra*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false}):null};
 const mapped=airlineFor(base);return {...base,airline_key:mapped?mapped.key:"",airline_canonical:mapped?mapped.name:base.airline};
}
function group(rs,k){const m=new Map();for(const r of rs){const v=r[k]||"未提供";m.set(v,(m.get(v)||0)+1);}return [...m.entries()].map(([name,count])=>({name,count})).sort((a,b)=>b.count-a.count);}
function summary(d){const rs=d.records.map(row),airlineRows=rs.map(r=>({...r,airline:r.airline_canonical||r.airline}));return {airport:d.airport,timezone:d.timezone,collected_at:d.collected_at,page_total:d.page_total,record_count_raw:d.record_count_raw,record_count_unique:d.record_count_unique,classification_counts:group(rs,"classification"),status_counts:group(rs,"status").slice(0,12),top_airlines:group(airlineRows,"airline").slice(0,15),top_origins:group(rs,"origin_code").slice(0,15),note:"仅统计当前 latest.json 快照。"};}
async function tool(name,args,d){
 if(name==="count_arrivals_by_time"){
  const date=args.date,startTime=args.start_time||"00:00",endTime=args.end_time;
  const validTime=x=>typeof x==="string"&&/^([01]\d|2[0-3]):[0-5]\d$/.test(x);
  if(!validDate(date)||!validTime(startTime)||!validTime(endTime)||startTime>=endTime)return {error:"日期或时间范围无效，请使用 YYYY-MM-DD 和 HH:mm，且开始时间必须早于结束时间。"};
  const manifest=await loadHistoryManifest(),day=manifest.days.find(x=>x.date===date);
  if(!day)return {date,available:false,error:"该日期没有历史归档，不能从最新快照推断历史到港数量。"};
  const rows=await loadHistoryDay(day);
  const toUnix=t=>Date.parse(date+"T"+t+":00+08:00")/1000;
  const start=toUnix(startTime),end=toUnix(endTime);
  const scheduled=rows.filter(r=>Number.isFinite(r.scheduled_arrival_unix)&&r.scheduled_arrival_unix>=start&&r.scheduled_arrival_unix<=end);
  const actual=rows.filter(r=>Number.isFinite(r.actual_arrival_unix)&&r.actual_arrival_unix>=start&&r.actual_arrival_unix<=end);
  const dayMeta=historyDayMeta.get(date)||{};
  const intervals=Array.isArray(dayMeta.coverage_intervals)?dayMeta.coverage_intervals:[];
  const overlaps=intervals.map(x=>({start_unix:Math.max(start,x.start_unix),end_unix:Math.min(end,x.end_unix)})).filter(x=>x.end_unix>x.start_unix).sort((a,b)=>a.start_unix-b.start_unix);
  let covered=0,cursor=start;
  for(const x of overlaps){if(x.start_unix>cursor)break;if(x.end_unix>cursor){covered+=x.end_unix-cursor;cursor=x.end_unix;}}
  const complete=cursor>=end;
  const coveredUntil=cursor>start?new Date(cursor*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false}):null;
  return {date,timezone:"Asia/Shanghai",time_range:startTime+"-"+endTime,coverage:dayMeta.coverage||day.coverage,coverage_complete:complete,coverage_ratio:Number((covered/(end-start)).toFixed(4)),covered_until_beijing:coveredUntil,first_capture_at:dayMeta.first_capture_at||day.first_capture_at,scheduled_arrivals_recorded:scheduled.length,actual_arrivals_recorded:actual.length,scheduled_flights:scheduled.slice(0,100).map(r=>({flight_number:r.flight_number,airline:r.airline_name,origin:r.origin_iata,scheduled_arrival_beijing:new Date(r.scheduled_arrival_unix*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false})})),actual_flights:actual.slice(0,100).map(r=>({flight_number:r.flight_number,airline:r.airline_name,origin:r.origin_iata,actual_arrival_beijing:new Date(r.actual_arrival_unix*1000).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai",hour12:false})})),note:complete?"查询时段覆盖完整，统计基于历史归档。":"查询时段未被历史采集完整覆盖；数量仅代表已归档记录，不能视为整个时段的最终总量。"};
 }

 const rs=d.records.map(row);
 if(name==="get_history_overview")return historyOverview(await loadHistoryManifest());
 if(name==="search_history_flights"||name==="group_history_flights"){
  const h=await historyDaysInRange(args.start_date,args.end_date);if(h.error)return h;
  if(name==="search_history_flights"){
   const filters={};for(const k of ["flight_number","registration","status"])if(typeof args[k]==="string"&&args[k].trim())filters[k]=args[k].trim().toLowerCase();
   const aq=typeof args.airline==="string"?args.airline.trim():"",oq=typeof args.origin==="string"?args.origin.trim().toLowerCase():"",acq=typeof args.aircraft==="string"?args.aircraft.trim().toLowerCase():"";
   if(!Object.keys(filters).length&&!aq&&!oq&&!acq)return {error:"历史航班检索至少需要一个筛选条件。"};
   const matches=h.rows.filter(r=>Object.entries(filters).every(([k,v])=>String(r[k]||"").toLowerCase().includes(v))&&airlineQueryMatch(r,aq)&&(!oq||[r.origin_code,r.origin_icao].some(v=>String(v||"").toLowerCase().includes(oq)))&&(!acq||String(r.aircraft||"").toLowerCase().includes(acq)));
   const limit=Math.min(200,Math.max(1,Number(args.limit)||30));
   return {date_range:{start:args.start_date,end:args.end_date},available_days:h.days.map(x=>({date:x.date,coverage:x.coverage,record_count:x.record_count})),missing_dates:h.missing_dates,matched_count:matches.length,returned_count:Math.min(matches.length,limit),matches:matches.slice(0,limit)};
  }
  const keys={airline:"airline_canonical",origin:"origin_code",aircraft:"aircraft"},k=keys[args.dimension];if(!k)return {error:"历史分组维度不支持。"};
  const gs=group(h.rows,k),limit=Math.min(30,Math.max(1,Number(args.limit)||15));
  return {date_range:{start:args.start_date,end:args.end_date},available_days:h.days.map(x=>({date:x.date,coverage:x.coverage,record_count:x.record_count})),missing_dates:h.missing_dates,total_records_loaded:h.rows.length,dimension:args.dimension,groups:gs.slice(0,limit),note:"历史归档不含可靠客货分类字段。"};
 }
 if(name==="compare_history_days"){
  if(!Array.isArray(args.dates)||!args.dates.length||args.dates.length>7||args.dates.some(x=>!validDate(x)))return {error:"请提供1至7个有效日期（YYYY-MM-DD）。"};
  const m=await loadHistoryManifest(),out=[];
  for(const date of [...new Set(args.dates)].sort()){
   const day=m.days.find(x=>x.date===date);if(!day){out.push({date,available:false});continue;}
   const rows=await loadHistoryDay(day);
   out.push({date,available:true,coverage:day.coverage,record_count:rows.length,top_airlines:group(rows.map(r=>({...r,airline:r.airline_canonical||r.airline})),"airline").slice(0,8),top_origins:group(rows,"origin_code").slice(0,8)});
  }
  return {days:out,note:"partial 日期为部分覆盖，记录数不可与 full 日期直接作完整全天比较。"};
 }
 if(name==="get_overview")return summary(d);
 if(name==="search_flights"){
  const filters={};for(const k of ["flight_number","registration","status"])if(typeof args[k]==="string"&&args[k].trim())filters[k]=args[k].trim().toLowerCase();
  const airlineQuery=typeof args.airline==="string"?args.airline.trim():"";
  const aircraftQuery=typeof args.aircraft==="string"?args.aircraft.trim().toLowerCase():"";
  const origin=typeof args.origin==="string"?args.origin.trim().toLowerCase():"";
  if(!Object.keys(filters).length&&!airlineQuery&&!aircraftQuery&&!origin)return {error:"至少需要一个筛选条件"};
  const airlineMatch=(r,q)=>airlineQueryMatch(r,q);
  const aircraftMatch=(r,q)=>{
   if(!q)return true;
   const code=String(r.aircraft_code||"").toLowerCase(),name=String(r.aircraft||"").toLowerCase();
   if(q==="b744")return code==="b744"||name.includes("747-400");
   if(q.includes("747")||q.includes("波音"))return name.includes("747")||code.startsWith("b74");
   return name.includes(q)||code.includes(q);
  };
  const matches=rs.filter(r=>Object.entries(filters).every(([k,v])=>String(r[k]||"").toLowerCase().includes(v))&&airlineMatch(r,airlineQuery)&&aircraftMatch(r,aircraftQuery)&&(!origin||[r.origin_code,r.origin_name].some(v=>String(v||"").toLowerCase().includes(origin))));
  const limit=Math.min(200,Math.max(1,Number(args.limit)||30));
  return {matched_count:matches.length,returned_count:Math.min(matches.length,limit),matches:matches.slice(0,limit)};
 }
 if(name==="group_flights"){
  const keys={airline:"airline",origin:"origin_code",aircraft:"aircraft",classification:"classification",status:"status"};
  const k=keys[args.dimension];if(!k)return {error:"不支持的分组维度"};
  const groupRows=args.dimension==="airline"?rs.map(r=>({...r,airline:r.airline_canonical||r.airline})):rs;
  const gs=group(groupRows,k),limit=Math.min(30,Math.max(1,Number(args.limit)||15));
  return {dimension:args.dimension,total_groups:gs.length,groups:gs.slice(0,limit)};
 }
 return {error:"未知工具"};
}
function msgText(m){if(typeof m?.content==="string")return m.content;if(Array.isArray(m?.content))return m.content.filter(x=>x&&x.type==="text").map(x=>x.text||"").join("");return "";}
function getMsg(r){return r&&r.choices&&r.choices[0]&&r.choices[0].message||r&&r.result&&r.result.choices&&r.result.choices[0]&&r.result.choices[0].message||null;}
async function ask(env,q,h,d){
 const messages=[{role:"system",content:SYSTEM+"\n当前最新快照概览（程序统计）：\n"+JSON.stringify(summary(d))+"\n历史归档索引概览：\n"+JSON.stringify(historyOverview(await loadHistoryManifest()))},...h.slice(-6).filter(m=>(m.role==="user"||m.role==="assistant")&&typeof m.content==="string").map(m=>({role:m.role,content:m.content.slice(0,1200)})),{role:"user",content:q}];
 const used=[];let usage=null;
 for(let i=0;i<3;i++){
  const r=await env.AI.run(MODEL,{messages,tools:TOOLS,tool_choice:"auto",max_tokens:1800,temperature:0.2,chat_template_kwargs:{enable_thinking:false}});usage=r&&r.usage||usage;
  const m=getMsg(r);if(!m){if(typeof r?.response==="string")return {answer:r.response,tools_used:used,usage};throw new Error("模型返回格式异常");}
  const calls=m.tool_calls||r&&r.tool_calls||[];
  if(!Array.isArray(calls)||!calls.length){const answer=msgText(m)||(typeof r?.response==="string"?r.response:"");if(!answer)throw new Error("模型返回了空消息（finish_reason="+String(r&&r.choices&&r.choices[0]&&r.choices[0].finish_reason||"unknown")+"），请重试");return {answer,tools_used:used,usage};}
  messages.push({role:"assistant",content:msgText(m)||null,tool_calls:calls});
  for(const c of calls){const name=c.function&&c.function.name||c.name;let args=c.function&&c.function.arguments!==undefined?c.function.arguments:c.arguments||{};if(typeof args==="string"){try{args=JSON.parse(args);}catch{args={};}}messages.push({role:"tool",tool_call_id:c.id||("call_"+i+"_"+used.length),content:JSON.stringify(await tool(name,args||{},d))});used.push(name);}
 }
 const r=await env.AI.run(MODEL,{messages,max_tokens:1800,temperature:0.2,chat_template_kwargs:{enable_thinking:false}});usage=r&&r.usage||usage;const m=getMsg(r);
 return {answer:msgText(m)||r&&r.response||"本次分析未能生成文字结果。",tools_used:used,usage};
}
const PAGE=String.raw`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAN 航班智能分析助手</title><style>
*{box-sizing:border-box}body{margin:0;background:#101a18;color:#edf4ef;font:16px system-ui,sans-serif}main{max-width:900px;margin:auto;padding:28px 18px 48px}header{border-bottom:1px solid #33443d;padding-bottom:18px;margin-bottom:20px}h1{font-size:25px;margin:0 0 8px;color:#e5c879}p{color:#bdc9c1;line-height:1.65}.meta,.note{font-size:12px;color:#9eafa5}.panel{background:#182622;border:1px solid #354940;border-radius:14px;padding:16px;margin:14px 0}label{display:block;font-size:13px;color:#c2d0c7;margin:8px 0}input,textarea,button{font:inherit;border-radius:9px;border:1px solid #52665b;padding:11px;background:#0f1916;color:#f1f5f2;width:100%}textarea{min-height:92px;resize:vertical}button{background:#c7a957;color:#18211c;border:0;font-weight:700;cursor:pointer;margin-top:10px}button:disabled{opacity:.55;cursor:wait}.row{display:flex;gap:8px}.row button{width:auto;min-width:86px}.examples{display:flex;flex-wrap:wrap;gap:8px}.examples button{width:auto;background:#24372f;color:#dce9e0;border:1px solid #465b4e;font-weight:500}.msg{border-bottom:1px solid #34453d;padding:12px 0}.role{font-size:12px;color:#d7b95f;margin-bottom:5px}#answer{white-space:pre-wrap;line-height:1.75;overflow-wrap:anywhere}</style></head><body><main>
<header><h1>CAN 航班智能分析助手</h1><p>基于 FR24 到达航班档案，使用 GLM-4.7-Flash 进行中文查询与分析。</p><div class="meta" id="status">正在读取服务状态……</div></header>
<section class="panel"><label for="token">访问密钥（只保存在当前浏览器标签页）</label><div class="row"><input id="token" type="password" autocomplete="off" placeholder="输入访问密钥"><button id="toggle" type="button">显示</button></div><p class="note">密钥仅保存在当前标签页的 sessionStorage，不写入航班档案或 GitHub 仓库。</p></section>
<section class="panel"><div class="examples"><button type="button" data-q="请概括当前最新快照的航班数据情况。">最新数据概况</button><button type="button" data-q="当前快照中哪些航空公司的航班最多？列出前十。">航空公司排名</button><button type="button" data-q="找出所有南方航空的到达航班，并列出航班号、出发地和计划到达时间。">查询南航航班</button><button type="button" data-q="按出发地统计航班数量，列出前十个出发地。">出发地统计</button><button type="button" data-q="请概括历史回滚归档的可用日期和覆盖情况。">历史归档概况</button><button type="button" data-q="比较2026年12月28日至2027年1月1日每天的到达航班数量和主要航空公司。">历史日期比较</button></div><label for="question">你想了解什么？</label><textarea id="question" placeholder="例如：今天从北京飞广州的航班有哪些？"></textarea><button id="send">提问并分析</button></section>
<section class="panel"><div id="chat"><p class="note">支持当前快照查询及 FR24 历史回滚归档检索；历史数据按需读取，并区分完整覆盖与部分覆盖日期。</p></div></section><p class="note">数据来源：CAN-Flight-Archive 最新快照及 rolling-24h-arrival-archive 历史回滚归档。历史数据按日期读取；部分覆盖日期会明确标注。</p></main>
<script>
const token=document.getElementById("token"),question=document.getElementById("question"),send=document.getElementById("send"),chat=document.getElementById("chat"),status=document.getElementById("status");token.value=sessionStorage.getItem("can-ai-token")||"";document.getElementById("toggle").onclick=()=>{token.type=token.type==="password"?"text":"password";};const history=[];
function add(role,value){const box=document.createElement("div");box.className="msg";const who=document.createElement("div");who.className="role";who.textContent=role==="user"?"你":"GLM-4.7-Flash";const body=document.createElement("div");body.id="answer";body.textContent=value;box.append(who,body);chat.append(box);box.scrollIntoView({behavior:"smooth",block:"end"});}
async function health(){try{const r=await fetch("/api/health"),j=await r.json();status.textContent="服务版本 "+j.version+" · 模型 "+j.model+" · 数据源 "+j.data_source;}catch{status.textContent="服务状态暂不可读取";}}
async function ask(q){const key=token.value.trim();if(!key){alert("请先输入访问密钥");return;}if(!q.trim())return;sessionStorage.setItem("can-ai-token",key);add("user",q);history.push({role:"user",content:q});question.value="";send.disabled=true;send.textContent="正在分析……";try{const r=await fetch("/api/chat",{method:"POST",headers:{"content-type":"application/json","authorization":"Bearer "+key},body:JSON.stringify({question:q,history:history.slice(0,-1).slice(-6)})});const j=await r.json();if(!r.ok)throw new Error(j.error||("HTTP "+r.status));const answer=j.answer+"\n\n最新快照："+j.snapshot.collected_at+"（北京时间），去重 "+j.snapshot.record_count_unique+" 条\n历史归档："+j.snapshot.history_manifest.available_days+" 个日期，索引记录 "+j.snapshot.history_manifest.total_records+" 条（更新于 "+j.snapshot.history_manifest.last_updated+"）\n工具调用："+(j.tools_used.length?j.tools_used.join("、"):"未调用");add("assistant",answer);history.push({role:"assistant",content:j.answer});}catch(e){add("assistant","请求失败："+e.message);}finally{send.disabled=false;send.textContent="提问并分析";}}
send.onclick=()=>ask(question.value);question.addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey))ask(question.value);});document.querySelectorAll("[data-q]").forEach(b=>b.onclick=()=>ask(b.dataset.q));health();
</script></body></html>`;
export default {async fetch(request,env){
 const u=new URL(request.url);
 if(request.method==="GET"&&u.pathname==="/")return new Response(PAGE,{headers:{"content-type":"text/html; charset=utf-8","cache-control":"no-store","x-can-ai-version":VERSION}});
 if(request.method==="GET"&&u.pathname==="/api/health")return json({status:"ok",version:VERSION,model:MODEL,data_source:"最新快照 + FR24历史回滚归档"});
 if(u.pathname!=="/api/chat")return json({error:"Not Found"},404);
 if(request.method!=="POST")return json({error:"Method Not Allowed"},405);
 const auth=request.headers.get("authorization")||"",provided=auth.startsWith("Bearer ")?auth.slice(7):"";
 if(!env.APP_TOKEN||!eq(provided,env.APP_TOKEN))return json({error:"访问密钥不正确"},401);
 const ip=request.headers.get("cf-connecting-ip")||"unknown";if(!allow(ip))return json({error:"请求过于频繁，请稍后再试"},429);
 let body;try{body=await request.json();}catch{return json({error:"请求内容不是有效 JSON"},400);}
 const q=typeof body.question==="string"?body.question.trim():"";if(!q||q.length>1000)return json({error:"问题不能为空，且不能超过 1000 个字符"},400);
 try{const d=await load(),a=await ask(env,q,Array.isArray(body.history)?body.history:[],d);return json({answer:a.answer,tools_used:a.tools_used,usage:a.usage,snapshot:{collected_at:d.collected_at,record_count_raw:d.record_count_raw,record_count_unique:d.record_count_unique,page_total:d.page_total,source:DATA_URL,history_manifest:historyOverview(await loadHistoryManifest())}});}
 catch(e){return json({error:"分析失败："+(e&&e.message||String(e))},502);}
}};
