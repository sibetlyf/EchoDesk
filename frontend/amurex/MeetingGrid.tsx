// Adapted from amurex-web/src/app/meetings/page.js (local data, same two-column layout).
import {FileText, Calendar, Clock} from "lucide-react"
type Card = {
 id:string; title:string; status:string; stored:boolean
 date:string; time:string; summary:string
}
export function MeetingGrid({filteredTranscripts}:{filteredTranscripts:Card[]}){
 return (
          <div className="meeting-grid">
            {filteredTranscripts.map((transcript) => (
              <div className="archiveCard" key={transcript.id}><button className="meeting-link" data-action="meeting" data-id={transcript.id}>
                <div className="meeting-tile">
                  <div className="tile-layout">
                    <div className="file-icon">
                      <FileText className="h-5 w-5" />
                    </div>
                    <div className="tile-body">
                      <h2 className="mb-2 font-medium text-white">
                        {transcript.title}<small>{transcript.status}</small>{transcript.stored&&<small className="filed18">已入笔记库</small>}
                      </h2>
                      {transcript.summary && (
                        <div className="tile-preview">
                          {transcript.summary}
                        </div>
                      )}
                      <div className="tile-detail">
                        <Calendar className="h-4 w-4" />
                        <span>{transcript.date}</span>
                      </div>
                      <div className="tile-meta">
                        <div className="tile-detail">
                          <Clock className="h-4 w-4" />
                          <span>{transcript.time}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </button>
              {['已整理','已中断','准备中'].includes(transcript.status)&&<button className="discardMeeting" aria-label={'删除会议 '+transcript.title} data-action="libraryDelete" data-id={transcript.id}>删除</button>}
              </div>
            ))}
          </div>
 )
}
