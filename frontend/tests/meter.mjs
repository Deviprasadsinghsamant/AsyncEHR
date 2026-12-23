// Manual integration fixture. No microphone permission, server API or loudspeaker.
import { readFileSync } from "node:fs";
import { build } from "esbuild";
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";

const bundle = await build({
  stdin: {
    loader: "jsx",
    resolveDir: fileURLToPath(new URL(".", import.meta.url)),
    contents: `
  import {useState,useRef} from 'react'
  import {createRoot} from 'react-dom/client'
  import {RecordingMeter,openMeter} from '../src/clinical/RecordingMeter.jsx'
  import '../src/shared/theme.css'
  import '../src/clinical/assistant.css'
  function Fixture(){
    const [input,set]=useState()
    function play(){
      const context=openMeter()
      const output=context.createMediaStreamDestination()
      const osc=context.createOscillator()
      const gain=context.createGain()
      gain.gain.value=0
      osc.connect(gain)
      gain.connect(output)
      osc.start()
      set({context,stream:output.stream,started:performance.now(),gain})
    }
    return <main className="card stack" style={{maxWidth:"420px",margin:"15px auto"}}>
       <h2>Simulated microphone</h2>
       {!input?<button onClick={play}>Start silent stream</button>:<>
        <RecordingMeter {...input}/>
        <button onClick={()=>input.gain.gain.value=0.12}>Send test signal</button>
        <button onClick={()=>input.gain.gain.value=0}>Silence</button>
        <button onClick={()=>{input.stream.getTracks().forEach(t=>t.stop());input.context.close();set(null)}}>Stop</button>
       </>}
    </main>
  }
  createRoot(document.getElementById("app")).render(<Fixture/>)
  `,
  },
  bundle: true,
  write: false,
  jsx: "automatic",
  outfile: "meter.js",
  external: ["/static/*"],
});
const voice = await build({
  entryPoints: [fileURLToPath(new URL("./voice-screen.jsx", import.meta.url))],
  bundle: true,
  write: false,
  jsx: "automatic",
  outfile: "voice.js",
  define: { "navigator.mediaDevices": "window.simulatedDevices" },
  external: ["/static/*"],
});
const server = createServer((req, res) => {
  if (req.url === "/static/dm-sans.woff2") {
    res.setHeader("Content-Type", "font/woff2");
    res.end(
      readFileSync(
        new URL(
          "../node_modules/@fontsource-variable/dm-sans/files/dm-sans-latin-wght-normal.woff2",
          import.meta.url,
        ),
      ),
    );
    return;
  }
  if (req.url === "/voice") {
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.end(
      '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/voice.css"><div id="root"></div><script src="/voice.js"></script>',
    );
    return;
  }
  if (req.url === "/") {
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.end(
      '<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/meter.css"><div id="app"></div><script src="/meter.js"></script>',
    );
    return;
  }
  if (
    !["/meter.js", "/meter.css", "/voice.js", "/voice.css"].includes(req.url)
  ) {
    res.writeHead(404);
    res.end();
    return;
  }
  res.setHeader(
    "Content-Type",
    req.url.endsWith(".css") ? "text/css" : "text/javascript",
  );
  res.end(
    (req.url.startsWith("/voice.") ? voice : bundle).outputFiles.find((file) =>
      file.path.endsWith(req.url.slice(1)),
    ).contents,
  );
});
const port = Number(process.env.METER_PORT || 8789);
server.listen(port, "127.0.0.1", () =>
  console.log("Meter fixture at http://127.0.0.1:" + port + "/"),
);
setTimeout(() => server.close(), 180000);
