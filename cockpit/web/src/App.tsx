import { useEffect, useState } from 'react'
import TopBar from './components/TopBar'
import Missions from './components/Missions'
import Viewport from './components/Viewport'
import Receipt from './components/Receipt'
import Strip from './components/Strip'
import Instruments from './components/Instruments'
import { Drawer, Inspector } from './components/Drawers'
import { GuardModal, ReplayBar, Toasts } from './components/Overlays'
import { TourBar, TourController, startTour } from './components/Tour'
import { connect, startClock, useS } from './store'
import Intro from './components/Intro'

function useNarrow(px = 1100) {
  const [n, setN] = useState(() => window.innerWidth < px)
  useEffect(() => {
    const on = () => setN(window.innerWidth < px)
    window.addEventListener('resize', on)
    return () => window.removeEventListener('resize', on)
  }, [px])
  return n
}

export default function App() {
  const narrow = useNarrow()
  const tech = useS(s => s.tech)
  useEffect(() => {
    connect()
    startClock()
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || e.metaKey || e.ctrlKey) return
      const S = useS.getState()
      const k = e.key.toLowerCase()
      if (k === 'escape') S.set({ panel: null, inspect: null })
      else if (k === 'h') S.set({ panel: S.panel === 'hangar' ? null : 'hangar' })
      else if (k === 'l') S.set({ panel: S.panel === 'logbook' ? null : 'logbook' })
      else if (k === 'j') S.set({ lens: !S.lens, panel: !S.lens ? 'score' : null })
      else if (k === 'g') startTour()
      else if (k === ' ' && S.view === 'replay' && S.replay) { e.preventDefault(); S.set({ replay: { ...S.replay, playing: !S.replay.playing } }) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="bg-deck h-full flex flex-col relative overflow-hidden">
      <TopBar />
      <TourBar />
      <TourController />
      {narrow ? (
        // phones and small tablets: one scrolling column, the browser first
        <main className="flex-1 min-h-0 overflow-y-auto scroll-thin flex flex-col gap-3 px-3 pb-3">
          <div className="h-[38vh] min-h-[260px] flex flex-col gap-3"><Viewport /></div>
          <ReplayBar />
          <div className="h-[70vh] min-h-[420px] flex flex-col"><Receipt /></div>
          <div className="h-[80vh] min-h-[480px] flex flex-col"><Missions /></div>
          {tech && <Strip />}
          <Instruments />
        </main>
      ) : (
      <main className="flex-1 min-h-0 grid gap-3 px-3 pb-3" style={{ gridTemplateColumns: 'minmax(280px, 310px) minmax(0, 1fr) minmax(360px, 420px)', gridTemplateRows: 'minmax(0,1fr) auto' }}>
        <Missions />
        <div className="flex flex-col gap-3 min-h-0">
          <Viewport />
          <ReplayBar />
          {tech && <Strip />}
        </div>
        <Receipt />
        <div className="col-span-3"><Instruments /></div>
      </main>
      )}
      <Drawer />
      <Inspector />
      <GuardModal />
      <Toasts />
      <Intro />
    </div>
  )
}
