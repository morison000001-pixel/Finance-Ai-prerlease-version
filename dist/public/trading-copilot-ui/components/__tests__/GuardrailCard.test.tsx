import { render, screen } from '@testing-library/react';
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
                history={[]}
                historyFetchedAt={null}
                isHistoryLoading={false}
                historyError={null}
                onAcknowledgeChange={() => {}}
                onRequestOverride={() => {}}
                onRefreshHistory={() => {}}
            />
        );
        expect(container.firstChild).toMatchSnapshot();
    });

    it('exposes accessible guardrail acknowledgement messaging', () => {
        render(
            <GuardrailCard
                status={PlanStatus.Idle}
                acknowledged={false}
                cooldownActive={false}
                overrideRequested={false}
                disableOverride
                history={[]}
                historyFetchedAt={null}
                isHistoryLoading={false}
                historyError={null}
                onAcknowledgeChange={() => {}}
                onRequestOverride={() => {}}
                onRefreshHistory={() => {}}
            />
        );

    const region = screen.getByRole('region', { name: 'Guardrail & Compliance' });
        expect(region).toBeInTheDocument();

    const acknowledgeToggle = screen.getByRole('checkbox', { name: 'Risk acknowledgement' });
    const acknowledgementStatus = screen.getByText('Without acknowledgement, the next plan or override remains blocked.');

        expect(acknowledgementStatus).toHaveAttribute('aria-live', 'polite');
        expect(acknowledgementStatus.getAttribute('id')).not.toBeNull();
        expect(acknowledgeToggle).toHaveAttribute('aria-describedby', acknowledgementStatus.getAttribute('id'));
    });
});
