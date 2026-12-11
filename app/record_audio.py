"""Windows endpoint loopback and optional microphone, in separate PCM streams."""
import time
from pathlib import Path
import pyaudiowpatch as pa

class AudioCapture:
    def __init__(self,base,mic,system):
        self.engine=pa.PyAudio()
        self.tracks=[]
        self.error=''
        try:
            if system:self.add(base,'system',self.engine.get_default_wasapi_loopback())
            if mic:
                info=self.engine.get_host_api_info_by_type(pa.paWASAPI)
                self.add(base,'mic',self.engine.get_device_info_by_index(info['defaultInputDevice']))
        except Exception:
            self.close();self.cleanup();raise

    def add(self,base,name,device):
        rate=int(device['defaultSampleRate']); channels=min(2,int(device['maxInputChannels']))
        if not channels:raise ValueError('音频设备无可用输入声道。')
        path=Path(str(base)+'.'+name+'.pcm')
        file=path.open('xb')
        track=dict(path=path,file=file,rate=rate,channels=channels,stream=None)
        self.tracks.append(track)
        def receive(data,count,timing,flags):
            try:
                # A silent render endpoint can stop delivering packets for seconds.
                expected=int((time.monotonic()-self.origin)*rate)-count
                missing=expected-file.tell()//(2*channels)
                if missing>rate//8:file.seek(missing*2*channels,1)
                file.write(data)
            except Exception as exc:
                self.error=str(exc);return None,pa.paAbort
            return None,pa.paContinue
        track['stream']=self.engine.open(format=pa.paInt16,channels=channels,rate=rate,
            input=True,input_device_index=device['index'],frames_per_buffer=1024,
            stream_callback=receive,start=False)

    def start(self):
        self.origin=time.monotonic()
        for track in self.tracks:track['stream'].start_stream()

    def close(self):
        for track in self.tracks:
            stream=track['stream']
            if stream:
                stream.close();track['stream']=None
            file=track['file']
            if not file.closed:
                duration=max(0,time.monotonic()-getattr(self,'origin',time.monotonic()))
                size=max(1,round(duration*track['rate']))*2*track['channels']
                if file.tell()<size:file.truncate(size)
                file.close()
        if self.engine:self.engine.terminate();self.engine=None

    def cleanup(self):
        for track in self.tracks:track['path'].unlink(missing_ok=True)

    def mux_args(self,video,output):
        args=['-v','error','-n','-i',str(video)]
        for t in self.tracks:
            args+=['-f','s16le','-ar',str(t['rate']),'-ac',str(t['channels']),'-i',str(t['path'])]
        mix='[1:a]anull[a]' if len(self.tracks)==1 else '[1:a][2:a]amix=inputs=2:duration=longest[a]'
        return args+['-filter_complex',mix,'-map','0:v:0','-map','[a]','-c:v','copy','-c:a','aac','-b:a','160k',
                     '-shortest','-movflags','+faststart',str(output)]
