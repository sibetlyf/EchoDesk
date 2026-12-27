"""Terminate only model children belonging to this app instance, even after abnormal exit."""
import win32job,uuid
_handles=[]
def bind(process):
 job=win32job.CreateJobObject(None,"EchoDesk-"+uuid.uuid4().hex)
 info=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
 info['BasicLimitInformation']['LimitFlags']|=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
 win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,info)
 try:win32job.AssignProcessToJobObject(job,int(process._handle))
 except Exception:
  process.terminate()
  raise ValueError('无法创建独立推理进程组，请改用现有 Ollama 或云服务')
 _handles.append(job)
