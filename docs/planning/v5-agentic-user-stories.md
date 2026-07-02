# User Stories: V5 Agentic Trading Nâng Cao

## Epic: E-004 - CMA-ES Evolutionary Gym

### US-401: Global Gene Optimization

**Story**:
As a Quant Engineer,
I want to use CMA-ES to evolve global strategy parameters,
So that the system naturally adjusts to market shifts without manual hardcoding.

**Acceptance Criteria**:
- [ ] AC-1: Implement `cma` library optimization loop over a predefined `Gene` dictionary (kelly_fraction, max_cap...).
- [ ] AC-2: Evaluation function runs strictly on Nested WFO to prevent meta-overfitting.
- [ ] AC-3: Auto-export strategy parameters to `config/strategy_genes_champion.json`.
- [ ] AC-4: Training script is wrapped in `spawn` context to prevent memory leaks during long iterations.

**Edge Cases**:
- EC-1: Optimization gets stuck in a local minimum → Introduce random restart capability.
- EC-2: Fitness function returns NaN due to zero trades → Assign maximum penalty.

**Dependencies**: Epic 0 v2 validation.
**Estimation**: L (7 days)

---

## Epic: E-005 - Debate Swarm & XAI

### US-501: LLM Judge Implementation

**Story**:
As an Operator,
I want an LLM to explain the model's logic when Quant and Metaphysics signals diverge,
So that I can trust the black-box AI and understand the risk context.

**Acceptance Criteria**:
- [ ] AC-1: PydanticAI Agent ingests feature importance data (from Quant) and Bazi/Mai Hoa logic (from Metaphysics).
- [ ] AC-2: Agent outputs a short explanatory text explaining the signal divergence.
- [ ] AC-3: Pydantic schema strictly enforces that the probability variable remains immutable (LLM cannot change the numbers).
- [ ] AC-4: Trigger condition: Divergence Score > 0.6.

**Edge Cases**:
- EC-1: OpenAI/Gemini API is down → Fallback to standard quant report without XAI.
- EC-2: LLM hallucination (references a feature not in data) → Measure Grounding Rate via validation step.

**Dependencies**: Epic 2 (Divergence Scanner), Epic 0 v2 validation.
**Estimation**: M (3 days)
