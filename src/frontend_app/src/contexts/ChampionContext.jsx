import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { getLeaderboard } from '../services/api';

const STORAGE_KEY = 'dinhso_champion_visibility';

/**
 * So khớp thông minh giữa tên truy vấn từ DB/API (như m3_combo2, m1_match2, cb2_meta, a_allocator)
 * và tên Champion đầy đủ trong Leaderboard (như MB_m3_combo2_win_81_0757_m3_combo2).
 */
export function isStreamMatch(queryName, champName) {
  if (!queryName || !champName) return false;
  if (queryName === champName) return true;

  const q = queryName.toLowerCase().trim();
  const c = champName.toLowerCase().trim();
  if (c === q) return true;

  // Danh sách các stream phân hệ tiêu chuẩn
  const STANDARD_STREAMS = [
    'm1_match2', 'm2_match2', 'm3_match2',
    'm1_combo2', 'm2_combo2', 'm3_combo2',
    'm1_top2', 'm2_top2', 'm3_top2',
    'm1_top3', 'm2_top3', 'm3_top3',
    'm1_match3', 'm2_match3', 'm3_match3',
    'a_allocator', 'm8_consensus', 'meta_evolution', 'cb2_meta', 'cb3_meta'
  ];

  for (const st of STANDARD_STREAMS) {
    const qMatches = q === st || q.includes(st) || 
      (st === 'm3_combo2' && q.includes('m3') && q.includes('combo2')) || 
      (st === 'cb2_meta' && (q.includes('cb2') || q.includes('combo2'))) ||
      (st === 'cb3_meta' && (q.includes('cb3') || q.includes('combo3')));
    const cMatches = c === st || c.includes(st) || 
      (st === 'm3_combo2' && c.includes('m3') && c.includes('combo2')) || 
      (st === 'cb2_meta' && (c.includes('cb2') || c.includes('combo2'))) ||
      (st === 'cb3_meta' && (c.includes('cb3') || c.includes('combo3')));
    if (qMatches && cMatches) {
      return true;
    }
  }

  // Phân hệ combo2 / match2
  if ((q.includes('combo2') || q.includes('cb2')) && (c.includes('combo2') || c.includes('cb2'))) {
    const qM = q.includes('m1') ? 'm1' : q.includes('m2') ? 'm2' : q.includes('m3') ? 'm3' : null;
    const cM = c.includes('m1') ? 'm1' : c.includes('m2') ? 'm2' : c.includes('m3') ? 'm3' : null;
    if (!qM || !cM) return (q === c || c.includes(q) || q.includes(c));
    return qM === cM;
  }

  if (q.includes('match2') && c.includes('match2')) {
    const qM = q.includes('m1') ? 'm1' : q.includes('m2') ? 'm2' : q.includes('m3') ? 'm3' : null;
    const cM = c.includes('m1') ? 'm1' : c.includes('m2') ? 'm2' : c.includes('m3') ? 'm3' : null;
    if (!qM || !cM) return (q === c || c.includes(q) || q.includes(c));
    return qM === cM;
  }

  // Ánh xạ tên viết tắt thuật toán (xgboost -> xgb, lightgbm -> lgb, catboost -> cat)
  const normQ = q.replace(/xgboost/g, 'xgb').replace(/lightgbm/g, 'lgb').replace(/catboost/g, 'cat');
  const normC = c.replace(/xgboost/g, 'xgb').replace(/lightgbm/g, 'lgb').replace(/catboost/g, 'cat');
  if (normC.includes(normQ) || normQ.includes(normC)) {
    return true;
  }

  return false;
}

const ChampionContext = createContext({
  allChampions: [],
  visibleChampions: new Set(),
  setAllChampions: () => {},
  toggleChampion: () => {},
  showAll: () => {},
  hideAll: () => {},
  isVisible: () => true,
});

export function ChampionProvider({ children }) {
  // Danh sách tất cả champions biết đến
  const [allChampions, setAllChampionsState] = useState([]);

  // Tập hợp tên champion được phép hiển thị (null = hiển thị tất cả)
  const [visibleChampions, setVisibleChampions] = useState(null);

  // Load từ localStorage khi khởi động
  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed)) {
          setVisibleChampions(new Set(parsed));
        }
      }
    } catch (e) {
      console.warn('[ChampionContext] Lỗi đọc localStorage:', e);
    }
  }, []);

  // Tự động fetch danh sách Champion khi khởi động App để sẵn sàng cho mọi tab (Overview, Grading, Leaderboard)
  useEffect(() => {
    let isMounted = true;
    getLeaderboard(true)
      .then(res => {
        if (isMounted && res.data && res.data.champions && res.data.champions.length > 0) {
          setAllChampions(res.data.champions);
        }
      })
      .catch(err => {
        console.warn('[ChampionContext] Không thể tự động fetch leaderboard:', err);
      });

    return () => {
      isMounted = false;
    };
  }, []);

  // Khi allChampions thay đổi, khởi tạo visibleChampions nếu chưa có
  const setAllChampions = useCallback((champList) => {
    // Append special meta-models so they appear in the ChampionSelector
    const SPECIAL_MODELS = [
      { name: 'a_allocator', region: 'MB' },
      { name: 'meta_evolution', region: 'MB' },
      { name: 'm8_consensus', region: 'MB' }
    ];
    
    const finalChampions = [...champList];
    SPECIAL_MODELS.forEach(sm => {
      if (!finalChampions.some(c => isStreamMatch(sm.name, c.name))) {
        finalChampions.push(sm);
      }
    });

    setAllChampionsState(finalChampions);
    setVisibleChampions(prev => {
      if (prev === null) {
        try {
          const saved = localStorage.getItem(STORAGE_KEY);
          if (saved) {
            const parsed = JSON.parse(saved);
            if (Array.isArray(parsed)) {
              const savedSet = new Set(parsed);
              // Auto-add brand-new champions chưa từng có trong localStorage
              // (phân biệt với champion bị user chủ động bỏ tick)
              const knownNames = new Set([...parsed]);
              const newChamps = finalChampions.filter(c => c.name && !knownNames.has(c.name));
              if (newChamps.length > 0) {
                newChamps.forEach(c => savedSet.add(c.name));
                persistToStorage(savedSet);
                console.info('[ChampionContext] Auto-added', newChamps.length, 'new champion(s):', newChamps.map(c => c.name));
              }
              return savedSet;
            }
          }
        } catch (e) {}
        // Lần đầu khởi tạo: hiển thị tất cả
        const allNames = new Set(finalChampions.map(c => c.name));
        persistToStorage(allNames);
        return allNames;
      }
      // Khi prev đã tồn tại: auto-add champion MỚI hoàn toàn chưa từng có
      // Giữ nguyên trạng thái hide/show cho champion cũ mà user đã chọn
      const updatedSet = new Set(prev);
      let hasNew = false;
      for (const champ of finalChampions) {
        if (champ.name && !prev.has(champ.name)) {
          // Champion mới chưa từng xuất hiện → mặc định hiển thị
          updatedSet.add(champ.name);
          hasNew = true;
          console.info('[ChampionContext] New champion detected, auto-showing:', champ.name);
        }
      }
      if (hasNew) {
        persistToStorage(updatedSet);
        return updatedSet;
      }
      return prev;
    });
  }, []);

  const persistToStorage = (set) => {
    try {
      if (set === null) {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        localStorage.setItem(STORAGE_KEY, JSON.stringify([...set]));
      }
    } catch (e) {
      console.warn('[ChampionContext] Lỗi ghi localStorage:', e);
    }
  };

  const toggleChampion = useCallback((name) => {
    setVisibleChampions(prev => {
      const current = prev ?? new Set(allChampions.map(c => c.name));
      const next = new Set(current);
      if (next.has(name)) {
        next.delete(name);
      } else {
        next.add(name);
      }
      persistToStorage(next);
      return next;
    });
  }, [allChampions]);

  const showAll = useCallback(() => {
    const allNames = new Set(allChampions.map(c => c.name));
    setVisibleChampions(allNames);
    persistToStorage(allNames);
  }, [allChampions]);

  const hideAll = useCallback(() => {
    const emptySet = new Set();
    setVisibleChampions(emptySet);
    persistToStorage(emptySet);
  }, []);

  const isVisible = useCallback((name) => {
    if (!name) return true;
    if (visibleChampions === null) return true;
    if (visibleChampions.size === 0) return false;

    // 1. Nếu là tên Champion đầy đủ (thuộc allChampions hoặc bắt đầu bằng MB_ / champion_)
    const isFullChampionName = allChampions.some(c => c.name === name) || name.startsWith('MB_') || name.startsWith('champion_');
    if (isFullChampionName) {
      return visibleChampions.has(name);
    }

    // 2. Nếu là mã phân hệ / short stream key từ DB (Overview, Grading, Analytics)
    // Trả về true nếu có ít nhất 1 Champion thuộc phân hệ đó đang được hiển thị
    if (visibleChampions.has(name)) return true;
    for (const visibleName of visibleChampions) {
      if (isStreamMatch(name, visibleName)) {
        return true;
      }
    }

    return false;
  }, [visibleChampions, allChampions]);

  return (
    <ChampionContext.Provider value={{
      allChampions,
      visibleChampions,
      setAllChampions,
      toggleChampion,
      showAll,
      hideAll,
      isVisible,
    }}>
      {children}
    </ChampionContext.Provider>
  );
}

export function useChampions() {
  return useContext(ChampionContext);
}
