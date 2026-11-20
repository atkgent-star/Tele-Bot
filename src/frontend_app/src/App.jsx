import React, { useState, useEffect, Suspense } from 'react';
import { LayoutDashboard, Settings, Activity, Trophy, Target, Sparkles, ShieldAlert, Ghost, Bot, PieChart, SlidersHorizontal } from 'lucide-react';
import Overview from './components/Overview';
import { ChampionProvider } from './contexts/ChampionContext';

// Code-splitting via React.lazy() cho các tab không phải landing screen
const StreamManager    = React.lazy(() => import('./components/StreamManager'));
const Leaderboard      = React.lazy(() => import('./components/Leaderboard'));
const ConfigManager    = React.lazy(() => import('./components/ConfigManager'));
const Grading          = React.lazy(() => import('./components/Grading'));
const AllocatorWidget  = React.lazy(() => import('./components/AllocatorWidget'));
const VltkDashboard    = React.lazy(() => import('./components/VltkDashboard'));
const DefensiveGuards  = React.lazy(() => import('./components/DefensiveGuards'));
const SwarmGraveyard   = React.lazy(() => import('./components/SwarmGraveyard'));
const AutoTrainManager = React.lazy(() => import('./components/AutoTrainManager'));
const ChampionSelector = React.lazy(() => import('./components/ChampionSelector'));

const TabFallback = () => (
  <div className="flex flex-col items-center justify-center h-64 text-gray-400 gap-3">
    <div className="animate-spin w-8 h-8 border-2 border-purple-500 border-t-transparent rounded-full" />
    <span className="text-sm font-medium">Đang tải module...</span>
  </div>
);

function App() {
  const [activeTab, setActiveTab] = useState('overview');
  const [sseConnected, setSseConnected] = useState(false);
  const [showChampionSelector, setShowChampionSelector] = useState(false);

  useEffect(() => {
    // Kết nối SSE để nhận real-time updates từ backend (Gap 14)
    const eventSource = new EventSource('/api/stream/dashboard');
    
    eventSource.onopen = () => {
      setSseConnected(true);
      console.log('[SSE] Connected to Dashboard Stream');
    };

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.event === 'refresh_signal') {
          // Báo cho toàn bộ app refresh lại data
          window.dispatchEvent(new CustomEvent('dashboard_refresh'));
        }
      } catch (err) {
        console.error('[SSE] JSON parse error:', err);
      }
    };

    eventSource.onerror = (err) => {
      setSseConnected(false);
      console.error('[SSE] Connection error. Reconnecting...', err);
    };

    return () => {
      eventSource.close();
    };
  }, []);

  const navItems = [
    { id: 'overview',   icon: <LayoutDashboard size={20} />, label: 'Overview' },
    { id: 'streams',    icon: <Activity size={20} />,        label: 'Streams & Pipelines' },
    { id: 'allocator',  icon: <PieChart size={20} />,        label: 'Vanguard Allocator' },
    { id: 'leaderboard',icon: <Trophy size={20} />,          label: 'Leaderboard' },
    { id: 'autotrain',  icon: <Bot size={20} />,             label: 'AutoTrain Manager' },
    { id: 'graveyard',  icon: <Ghost size={20} />,           label: 'Swarm Graveyard' },
    { id: 'oracle',     icon: <Sparkles size={20} />,        label: 'VLTK Oracle' },
    { id: 'guards',     icon: <ShieldAlert size={20} />,     label: 'Defensive Guards' },
    { id: 'grading',    icon: <Target size={20} />,          label: 'Grading & Analytics' },
    { id: 'config',     icon: <Settings size={20} />,        label: 'Settings & Tele-Bot' }
  ];

  // Các tab có hỗ trợ champion filtering
  const filterSupportedTabs = new Set(['overview', 'leaderboard', 'grading']);

  const renderContent = () => {
    switch (activeTab) {
      case 'overview':    return <Overview />;
      case 'streams':     return <StreamManager />;
      case 'allocator':   return <AllocatorWidget />;
      case 'leaderboard': return <Leaderboard />;
      case 'autotrain':   return <AutoTrainManager />;
      case 'graveyard':   return <SwarmGraveyard />;
      case 'oracle':      return <VltkDashboard />;
      case 'guards':      return <DefensiveGuards />;
      case 'grading':     return <Grading />;
      case 'config':      return <ConfigManager />;
      default:            return <Overview />;
    }
  };

  return (
    <ChampionProvider>
      <div className="flex h-screen bg-[#121214] text-gray-100 font-sans">
        {/* Sidebar */}
        <aside className="w-64 bg-[#1a1a1f] border-r border-[#2e2e36] flex flex-col shrink-0">
          <div className="p-6 border-b border-[#2e2e36]">
            <h1 className="text-xl font-bold bg-gradient-to-r from-purple-400 to-blue-400 bg-clip-text text-transparent">DestinyQuant</h1>
            <p className="text-xs text-gray-400 mt-1">v2.0 Evolution Engine</p>
          </div>
          
          <nav className="flex-1 py-4">
            <ul className="space-y-2 px-3">
              {navItems.map(item => (
                <li key={item.id}>
                  <button
                    onClick={() => setActiveTab(item.id)}
                    className={`w-full flex items-center gap-3 px-4 py-3 rounded-lg transition-all duration-200 ${
                      activeTab === item.id 
                        ? 'bg-purple-500/10 text-purple-400 font-medium border border-purple-500/20' 
                        : 'text-gray-400 hover:text-gray-200 hover:bg-[#25252b]'
                    }`}
                  >
                    {item.icon}
                    <span>{item.label}</span>
                  </button>
                </li>
              ))}
            </ul>
          </nav>
          
          <div className="p-4 border-t border-[#2e2e36]">
            <div className="flex items-center gap-3">
              <div className={`w-2 h-2 rounded-full ${sseConnected ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`}></div>
              <span className="text-sm text-gray-400">{sseConnected ? 'Realtime Connected' : 'Disconnected'}</span>
            </div>
          </div>
        </aside>

        {/* Main Content */}
        <main className="flex-1 flex flex-col overflow-hidden min-w-0">
          <header className="h-16 border-b border-[#2e2e36] bg-[#1a1a1f]/80 backdrop-blur-sm flex items-center px-8 shrink-0 justify-between">
            <h2 className="text-lg font-medium text-gray-200">{navItems.find(i => i.id === activeTab)?.label}</h2>

            {/* Champion Filter Button — chỉ hiện ở các tab hỗ trợ */}
            {filterSupportedTabs.has(activeTab) && (
              <button
                id="btn-champion-selector"
                onClick={() => setShowChampionSelector(true)}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all duration-200 bg-purple-500/10 text-purple-400 border-purple-500/25 hover:bg-purple-500/20 hover:border-purple-500/50"
                title="Chọn Champions hiển thị"
              >
                <SlidersHorizontal size={14} />
                Chọn Champions
              </button>
            )}
          </header>
          
          <div className="flex-1 overflow-auto p-8 bg-[#121214]">
            <div className="max-w-6xl mx-auto w-full">
              <Suspense fallback={<TabFallback />}>
                {renderContent()}
              </Suspense>
            </div>
          </div>
        </main>

        {/* Champion Selector Overlay */}
        {showChampionSelector && (
          <Suspense fallback={null}>
            <ChampionSelector onClose={() => setShowChampionSelector(false)} />
          </Suspense>
        )}
      </div>
    </ChampionProvider>
  );
}

export default App;
