from src.strategy.evolutionary_gym import EvolutionaryGym

print("=== BACKTEST MIỀN TRUNG ===")
gym = EvolutionaryGym(region='MT')
gym.run()

print("\n=== BACKTEST MIỀN NAM ===")
gym = EvolutionaryGym(region='MN')
gym.run()
