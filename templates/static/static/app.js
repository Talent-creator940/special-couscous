const chat=document.getElementById("chat");
const input=document.getElementById("input");
const form=document.getElementById("form");
const fileInput=document.getElementById("file");
const mic=document.getElementById("mic");

function add(text,who,img){
  const d=document.createElement("div");
  d.className="msg "+who;
  if(img){
    const i=document.createElement("img");
    i.src=img;
    i.alt="Uploaded picture";
    d.appendChild(i);
  }
  const s=document.createElement("span");
  s.textContent=text;
  d.appendChild(s);
  if(who==="ai"){
    const b=document.createElement("button");
    b.type="button";
    b.className="speak";
    b.textContent="🔊 Listen";
    b.onclick=function(){speak(s.textContent);};
    d.appendChild(document.createElement("br"));
    d.appendChild(b);
  }
  chat.appendChild(d);
  chat.scrollTop=chat.scrollHeight;
  return s;
}

function speak(text){
  if(!("speechSynthesis" in window))return;
  speechSynthesis.cancel();
  const clean=text.replace(/\[[^\]]+\]/g,"").slice(0,600);
  const u=new SpeechSynthesisUtterance(clean);
  u.lang="en-US";
  speechSynthesis.speak(u);
}

async function post(url,options,wait){
  try{
    const r=await fetch(url,options);
    const d=await r.json();
    wait.textContent=(d.answer||"No answer.")+"\n\n["+(d.brain||"premium")+"]";
  }catch(e){
    wait.textContent="Server sleeping. Wait 1 minute, try again.";
  }
  chat.scrollTop=chat.scrollHeight;
}

function send(q){
  add(q,"me");
  const wait=add("Premium Vision thinking...","ai");
  post("/chat",{
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify({message:q})
  },wait);
}

form.onsubmit=function(e){
  e.preventDefault();
  const q=input.value.trim();
  if(q)send(q);
  input.value="";
};

document.querySelectorAll(".chips button").forEach(function(b){
  b.onclick=function(){send(b.dataset.q);};
});

function uploadFile(f){
  const img=f.type.startsWith("image/")?URL.createObjectURL(f):null;
  add("Sending: "+f.name,"me",img);
  const wait=add("Premium Vision analysing...","ai");
  const fd=new FormData();
  fd.append("file",f);
  post("/upload",{method:"POST",body:fd},wait);
}

fileInput.onchange=function(){
  if(fileInput.files[0])uploadFile(fileInput.files[0]);
  fileInput.value="";
};

let rec=null;
let chunks=[];

mic.onclick=async function(){
  if(rec&&rec.state==="recording"){
    rec.stop();
    return;
  }
  try{
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});
    rec=new MediaRecorder(stream);
    chunks=[];
    rec.ondataavailable=function(e){
      if(e.data.size>0)chunks.push(e.data);
    };
    rec.onstop=function(){
      mic.classList.remove("rec");
      mic.textContent="🎤";
      stream.getTracks().forEach(function(t){t.stop();});
      const blob=new Blob(chunks,{type:rec.mimeType||"audio/webm"});
      const ext=blob.type.includes("mp4")?"m4a":"webm";
      uploadFile(new File([blob],"voice."+ext,{type:blob.type}));
    };
    rec.start();
    mic.classList.add("rec");
    mic.textContent="■";
    add("Recording... tap ■ to send voice","ai");
  }catch(e){
    add("Mic blocked. Allow microphone in browser settings.","ai");
  }
};

add("Mhoro, TalentC Premium Vision.\nType, tap + for picture/PDF, or tap 🎤 and speak.\nTap 🔊 Listen for voice assistant.","ai");
