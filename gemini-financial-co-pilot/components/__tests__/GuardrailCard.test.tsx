import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { GuardrailCard } from '../cards/GuardrailCard';
import { PlanStatus } from '../../types';

describe('GuardrailCard', () => {
    it('matches snapshot', () => {
        const { container } = render(
            <GuardrailCard
                status={PlanStatus.Cooldown}
                acknowledged={false}
                cooldownActive
                overrideRequested={false}
                disableOverride
                onAcknowledgeChange={() => {}}
                onRequestOverride={() => {}}
            />
        );
        expect(container.firstChild).toMatchSnapshot();
    });
});
