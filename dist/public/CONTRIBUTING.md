# Contributing to Finance-AI

Thank you for your interest in contributing! This guide will help you get started.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Workflow](#development-workflow)
- [Coding Standards](#coding-standards)
- [Testing](#testing)
- [Pull Request Process](#pull-request-process)
- [Issue Guidelines](#issue-guidelines)

## Code of Conduct

We are committed to providing a welcoming and inclusive environment. Please:
- Be respectful and considerate
- Welcome newcomers and help them get started
- Focus on constructive feedback
- Respect differing viewpoints and experiences
- Follow all applicable licenses listed in [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md) when building on top of this repository.

## Getting Started

### Prerequisites

- Python 3.12+
- Java 21+
- Maven 3.9+
- Node.js 18+ (for UI development)
- Git

### Setting Up Development Environment

```bash
# Clone the repository
git clone https://github.com/morison000001-pixel/finance-AI-.git
cd finance-AI-

# Set up Python environment
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r orchestrator/requirements.txt -r ml/requirements.txt

# Install development tools
pip install pytest pytest-cov black isort mypy

# Build Java components
mvn clean install

# Set up UI (optional)
cd trading-copilot-ui
npm install
```

### Running Tests

```bash
# Python tests
pytest tests/ orchestrator/tests/

# Java tests
mvn test

# UI tests
cd trading-copilot-ui
npm test
```

## Development Workflow

### 1. Choose or Create an Issue

- Browse [existing issues](https://github.com/morison000001-pixel/finance-AI-/issues)
- Look for `good first issue` labels for beginner-friendly tasks
- Comment on the issue to indicate you're working on it

### 2. Create a Branch

```bash
git checkout -b feature/your-feature-name
# or
git checkout -b fix/bug-description
```

### 3. Make Changes

- Write clean, well-documented code
- Follow coding standards (see below)
- Add tests for new functionality
- Update documentation as needed

### 4. Commit Your Changes

```bash
git add .
git commit -m "feat: add new indicator for momentum analysis"
```

**Commit Message Format**:
```
<type>: <subject>

<body>

<footer>
```

**Types**:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `test`: Adding or updating tests
- `chore`: Maintenance tasks

### 5. Push and Create Pull Request

```bash
git push origin feature/your-feature-name
```

Then create a pull request on GitHub.

## Coding Standards

### Python

**Style Guide**: Follow PEP 8

```python
# Use type hints
def calculate_rsi(prices: List[float], period: int = 14) -> List[float]:
    """Calculate Relative Strength Index.
    
    Args:
        prices: List of closing prices
        period: RSI period (default: 14)
        
    Returns:
        List of RSI values
    """
    pass

# Use docstrings for all public functions
# Keep functions focused and single-purpose
# Maximum line length: 100 characters
```

**Tools**:
```bash
# Format code
black orchestrator/ ml/ tests/

# Sort imports
isort orchestrator/ ml/ tests/

# Type checking
mypy orchestrator/
```

### Java

**Style Guide**: Follow Google Java Style Guide

```java
// Use meaningful names
public class MovingAverageIndicator extends CachedIndicator<Num> {
    private final int barCount;
    
    /**
     * Constructor.
     * 
     * @param indicator the indicator
     * @param barCount the time frame
     */
    public MovingAverageIndicator(Indicator<Num> indicator, int barCount) {
        super(indicator);
        this.barCount = barCount;
    }
}
```

**Tools**:
```bash
# Format code
mvn formatter:format

# Check style
mvn checkstyle:check
```

### TypeScript/React

**Style Guide**: Follow Airbnb JavaScript Style Guide

```typescript
// Use functional components with hooks
export const ChatInterface: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  
  return (
    <div className="chat-container">
      {messages.map(msg => (
        <MessageCard key={msg.id} message={msg} />
      ))}
    </div>
  );
};

// Use TypeScript for type safety
interface Message {
  id: string;
  text: string;
  sender: Sender;
}
```

**Tools**:
```bash
# Lint
npm run lint

# Format
npm run format

# Type check
npm run lint:types
```

## Testing

### Python Tests

```python
import pytest
from orchestrator.plan_builder import build_plan

def test_build_plan_with_valid_intent():
    """Test plan building with valid intent."""
    intent = {"name": "Backtest", "entities": {"symbol": "BTCUSDT"}}
    plan = build_plan(intent)
    assert plan["symbol"] == "BTCUSDT"
    assert "steps" in plan
```

**Coverage Requirements**:
- New features: ≥ 80% coverage
- Bug fixes: Add regression test
- Run: `pytest --cov=orchestrator tests/`

### Java Tests

```java
@Test
public void testSMACalculation() {
    BarSeries series = createSampleSeries();
    SMAIndicator sma = new SMAIndicator(new ClosePriceIndicator(series), 10);
    
    assertEquals(100.5, sma.getValue(9).doubleValue(), 0.01);
}
```

**Coverage Requirements**:
- Core indicators: ≥ 90% coverage
- Strategies: ≥ 80% coverage
- Run: `mvn test jacoco:report`

### UI Tests

```typescript
import { render, screen } from '@testing-library/react';
import { ChatInterface } from './ChatInterface';

test('renders chat input', () => {
  render(<ChatInterface />);
  const input = screen.getByPlaceholderText(/type your message/i);
  expect(input).toBeInTheDocument();
});
```

**Coverage Requirements**:
- Components: ≥ 70% coverage
- Run: `npm run test:coverage`

## Pull Request Process

### Before Submitting

- [ ] Tests pass locally
- [ ] Code follows style guidelines
- [ ] Documentation updated
- [ ] Commit messages follow convention
- [ ] Branch is up to date with `master`

### PR Template

```markdown
## Description
Brief description of changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Testing
- [ ] Unit tests added/updated
- [ ] Integration tests pass
- [ ] Manual testing completed

## Checklist
- [ ] Code follows style guidelines
- [ ] Self-review completed
- [ ] Documentation updated
- [ ] No new warnings generated
```

### Review Process

1. **Automated Checks**: CI/CD runs tests and linters
2. **Code Review**: Maintainer reviews code quality and design
3. **Discussion**: Address feedback and make changes
4. **Approval**: Maintainer approves after satisfactory review
5. **Merge**: Squash and merge into `master`

## Issue Guidelines

### Bug Reports

```markdown
**Describe the bug**
Clear description of the issue

**To Reproduce**
Steps to reproduce:
1. Run command '...'
2. Enter input '...'
3. See error

**Expected behavior**
What should happen

**Environment**
- OS: [e.g., Ubuntu 24.04]
- Python version: [e.g., 3.12.1]
- Java version: [e.g., 21.0.1]

**Additional context**
Logs, screenshots, etc.
```

### Feature Requests

```markdown
**Problem Statement**
What problem does this solve?

**Proposed Solution**
How should it work?

**Alternatives Considered**
Other approaches you've thought about

**Additional Context**
Use cases, examples, etc.
```

## Areas for Contribution

### 🟢 Good First Issues
- Documentation improvements
- Test coverage additions
- Bug fixes with clear reproduction steps
- UI/UX enhancements

### 🟡 Intermediate
- New technical indicators
- Strategy templates
- ML model improvements
- Performance optimizations

### 🔴 Advanced
- Architecture changes
- New ML models
- Event bus enhancements
- Distributed system features

## Getting Help

- **Documentation**: Check `docs/` folder
- **Discussions**: Use GitHub Discussions for questions
- **Issues**: Report bugs or request features
- **Discord**: [Join our community](link-to-discord) (coming soon)

## Recognition

Contributors will be:
- Listed in `AUTHORS` file
- Mentioned in release notes
- Credited in documentation

Thank you for contributing! 🚀
