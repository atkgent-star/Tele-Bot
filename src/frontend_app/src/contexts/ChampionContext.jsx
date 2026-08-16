import { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { getLeaderboard } from '../services/api';

const STORAGE_KEY = 'dinhso_champion_visibility';

/**
 * Hàm so sánh tên model giữa DB (như cb3_meta, m1_combo3) và tên Champion trong Leaderboard (như MB_m1_combo3_win_260202)
 */
function isModelMatch(queryName, champName) {
  if (!queryName || !champName) return false;
  if (queryName === champName) return true;

  const q = queryName.toLowerCase();
  const c = champName.toLowerCase();

  if (c === q || c.includes(q) || q.includes(c)) return true;

  // Ánh xạ Combo model
  if ((q === 'cb2_meta' || q.includes('cb2')) && c.includes('combo2')) return true;
  if ((q === 'cb3_meta' || q.includes('cb3')) && c.includes('combo3')) return true;
  if ((c === 'cb2_meta' || c.includes('cb2')) && q.includes('combo2')) return true;
  if ((c === 'cb3_meta' || c.includes('cb3')) && q.includes('combo2')) return true;

  // Ánh xạ tên viết tắt thuật toán
  const normQ = q.replace('xgboost', 'xgb').replace('lightgbm', 'lgb').replace('catboost', 'cat');
  const normC = c.replace('xgboost', 'xgb').replace('lightgbm', 'lgb').replace('catboost', 'cat');

  return normC.includes(normQ) || normQ.includes(normC);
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
    getLeaderboard()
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
      if (!finalChampions.some(c => isModelMatch(sm.name, c.name))) {
        finalChampions.push(sm);
      }
    });

    setAllChampionsState(finalChampions);
    setVisibleChampions(prev => {
      if (prev === null) {
        // Lần đầu: hiển thị tất cả
        const allNames = new Set(finalChampions.map(c => c.name));
        persistToStorage(allNames);
        return allNames;
      }
      // Tự động thêm các model mới phát hiện vào tập hiển thị
      const updated = new Set(prev);
      finalChampions.forEach(c => updated.add(c.name));
      persistToStorage(updated);
      return updated;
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
    setVisibleChampions(new Set());
    persistToStorage(new Set());
  }, []);

  const isVisible = useCallback((name) => {
    if (!name) return true;
    if (visibleChampions === null) return true;

    // Check if this model is even tracked by the leaderboard
    // (If not tracked, e.g. M8, a_allocator, we always want it visible so they don't get wrongly hidden)
    let isTracked = false;
    for (const champ of allChampions) {
      if (isModelMatch(name, champ.name)) {
        isTracked = true;
        break;
      }
    }

    if (!isTracked) {
      return true; // Always show special/meta models not in the leaderboard
    }

    if (visibleChampions.size === 0) return false;

    // Direct match
    if (visibleChampions.has(name)) return true;

    // Fuzzy/flexible match for model names from DB (e.g., cb3_meta vs MB_m1_combo3_win_260202)
    for (const visibleName of visibleChampions) {
      if (isModelMatch(name, visibleName)) {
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
