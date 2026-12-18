import { CheckCircle2, Circle } from 'lucide-react'

export default function EventTimeline({ timeline = [] }) {
  if (!timeline.length) {
    return <p className="text-sm text-slate-500">No stage timeline loaded yet.</p>
  }

  return (
    <ol className="relative border-l border-slate-200 ml-3 space-y-4">
      {timeline.map((step) => (
        <li key={step.stage_number} className="ml-6">
          <span
            className={`absolute -left-3 flex items-center justify-center w-6 h-6 rounded-full ring-4 ring-white ${
              step.is_completed ? 'bg-emerald-100 text-emerald-600' : 'bg-slate-100 text-slate-400'
            }`}
          >
            {step.is_completed ? <CheckCircle2 className="w-4 h-4" /> : <Circle className="w-3.5 h-3.5" />}
          </span>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className={`text-sm font-medium ${step.is_completed ? 'text-slate-900' : 'text-slate-500'}`}>
              {step.stage_number}. {step.stage_name}
            </p>
            {step.details?.occurred_at && (
              <span className="text-xs text-slate-400">
                {new Date(step.details.occurred_at).toLocaleString()}
              </span>
            )}
          </div>
          {step.details?.notes && (
            <p className="text-xs text-slate-600 mt-0.5">{step.details.notes}</p>
          )}
        </li>
      ))}
    </ol>
  )
}
