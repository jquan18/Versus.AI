import React from 'react';

export interface StepDef {
  label: string;
  description: string;
}

interface StepperProps {
  steps: StepDef[];
  currentStep: number;
  onStepClick?: (step: number) => void;
}

export default function Stepper({ steps, currentStep, onStepClick }: StepperProps) {
  return (
    <div className="card px-6 py-4">
      <div className="flex items-center justify-between">
        {steps.map((step, idx) => {
          const isCompleted = idx < currentStep;
          const isActive = idx === currentStep;
          const isClickable = onStepClick && idx <= currentStep;

          return (
            <React.Fragment key={idx}>
              {/* Step indicator */}
              <button
                type="button"
                onClick={() => isClickable && onStepClick(idx)}
                disabled={!isClickable}
                className={`flex items-center gap-3 transition-base ${
                  isClickable ? 'cursor-pointer' : 'cursor-default'
                }`}
              >
                {/* Circle */}
                <div
                  className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-semibold border-2 transition-base ${
                    isCompleted
                      ? 'bg-success border-success text-white'
                      : isActive
                        ? 'bg-primary border-primary text-white'
                        : 'bg-transparent border-border text-text-faint'
                  }`}
                >
                  {isCompleted ? (
                    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                    </svg>
                  ) : (
                    idx + 1
                  )}
                </div>

                {/* Text */}
                <div className="text-left hidden sm:block">
                  <div
                    className={`text-sm font-medium leading-none ${
                      isActive ? 'text-text-primary' : isCompleted ? 'text-success' : 'text-text-faint'
                    }`}
                  >
                    {step.label}
                  </div>
                  <div className="text-[11px] text-text-faint mt-0.5">{step.description}</div>
                </div>
              </button>

              {/* Connector line */}
              {idx < steps.length - 1 && (
                <div className="flex-1 mx-4 hidden sm:block">
                  <div
                    className={`h-px transition-base ${
                      idx < currentStep ? 'bg-success' : 'bg-border'
                    }`}
                  />
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
}
