import { test, expect, describe, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import React from 'react';
import { ChampionProvider, useChampions } from '../src/contexts/ChampionContext';

afterEach(cleanup);

function TestComponent() {
  const { 
    setAllChampions, 
    toggleChampion, 
    showAll, 
    hideAll, 
    isVisible 
  } = useChampions();

  return (
    <div>
      <div data-testid="visible-champ-a">{isVisible('MB_m1_combo3_win_260202') ? 'true' : 'false'}</div>
      <div data-testid="visible-champ-cb3">{isVisible('cb3_meta') ? 'true' : 'false'}</div>
      <div data-testid="visible-champ-xgb">{isVisible('m1_xgboost') ? 'true' : 'false'}</div>
      <button onClick={() => setAllChampions([{ name: 'MB_m1_combo3_win_260202' }, { name: 'MB_m1_xgb_win_260202' }])}>Set Champs</button>
      <button onClick={() => toggleChampion('MB_m1_combo3_win_260202')}>Toggle ChampA</button>
      <button onClick={hideAll}>Hide All</button>
      <button onClick={showAll}>Show All</button>
    </div>
  );
}

describe('ChampionContext', () => {
  test('initializes as visible for all', async () => {
    localStorage.clear();
    
    render(
      <ChampionProvider>
        <TestComponent />
      </ChampionProvider>
    );

    expect(screen.getByTestId('visible-champ-a').textContent).toBe('true');
  });

  test('toggles champion visibility correctly and matches model names flexibly', async () => {
    localStorage.clear();
    const user = userEvent.setup();
    render(
      <ChampionProvider>
        <TestComponent />
      </ChampionProvider>
    );
    
    // Seed champions
    await user.click(screen.getByText('Set Champs'));
    
    // Flexible model name matching test (cb3_meta should match MB_m1_combo3_win_260202)
    expect(screen.getByTestId('visible-champ-cb3').textContent).toBe('true');
    expect(screen.getByTestId('visible-champ-xgb').textContent).toBe('true');

    // Toggle ChampA off
    await user.click(screen.getByText('Toggle ChampA'));
    expect(screen.getByTestId('visible-champ-a').textContent).toBe('false');
    expect(screen.getByTestId('visible-champ-cb3').textContent).toBe('false');
    
    // Show all
    await user.click(screen.getByText('Show All'));
    expect(screen.getByTestId('visible-champ-a').textContent).toBe('true');
    expect(screen.getByTestId('visible-champ-cb3').textContent).toBe('true');
  });
});
