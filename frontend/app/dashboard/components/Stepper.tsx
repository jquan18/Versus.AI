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
    <div className="card p-1 animate-fade-in">
      <div className="bg-surface-hover/30 rounded-lg px-6 py-4">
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
                  className={`flex items-center gap-3 transition-all duration-300 ${
                    isClickable ? 'cursor-pointer hover:scale-[1.02]' : 'cursor-default'
                  }`}
                >
                  {/* Circle */}
                  <div className="relative">
                    <div
                      className={`w-9 h-9 rounded-full flex items-center justify-center text-xs font-bold border-2 transition-all duration-300 ${
                        isCompleted
                          ? 'bg-gradient-to-br from-success to-emerald-600 border-success/40 text-white shadow-md shadow-success/20'
                          : isActive
                            ? 'bg-gradient-to-br from-primary to-indigo-600 border-primary/40 text-white shadow-md shadow-primary/20'
                            : 'bg-surface-active border-border text-text-faint'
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
                    {/* Active glow ring */}
                    {isActive && (
                      <div className="absolute -inset-1 rounded-full bg-primary/20 blur-sm animate-pulse" />
                    )}
                  </div>

                  {/* Text */}
                  <div className="text-left hidden sm:block">
                    <div
                      className={`text-sm font-semibold leading-none transition-colors duration-300 ${
                        isActive ? 'text-text-primary' : isCompleted ? 'text-success' : 'text-text-faint'
                      }`}
                    >
                      {step.label}
                    </div>
                    <div className={`text-[11px] mt-1 transition-colors duration-300 ${
                      isActive ? 'text-text-muted' : 'text-text-faint'
                    }`}>
                      {step.description}
                    </div>
                  </div>
                </button>

                {/* Connector line */}
                {idx < steps.length - 1 && (
                  <div className="flex-1 mx-4 hidden sm:block">
                    <div className="relative h-0.5 rounded-full bg-border overflow-hidden">
                      <div
                        className={`absolute inset-y-0 left-0 rounded-full transition-all duration-700 ${
                          idx < currentStep
                            ? 'bg-gradient-to-r from-success to-success w-full'
                            : 'bg-transparent w-0'
                        }`}
                      />
                    </div>
                  </div>
                )}
              </React.Fragment>
            );
          })}
        </div>
      </div>
    </div>
  );
}
