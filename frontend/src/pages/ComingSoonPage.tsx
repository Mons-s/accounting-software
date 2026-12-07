interface Props { title: string }

export function ComingSoonPage({ title }: Props) {
  return (
    <div className="flex flex-col items-center justify-center h-full p-8 text-center">
      <div className="text-6xl mb-4">🚧</div>
      <h2 className="text-xl font-bold text-slate-700 mb-2">{title}</h2>
      <p className="text-slate-400 text-sm max-w-sm">
        This module is coming soon. The backend models and accounting logic are
        already built — the UI is next on the roadmap.
      </p>
    </div>
  )
}
