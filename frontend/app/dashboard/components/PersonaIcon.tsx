import React from 'react';

interface PersonaIconProps {
  icon: string | React.ReactNode;
  className?: string;
  alt?: string;
}

export default function PersonaIcon({ icon, className = 'w-8 h-8', alt = '' }: PersonaIconProps) {
  if (React.isValidElement(icon)) {
    try {
      return React.cloneElement(icon as React.ReactElement, {
        className: `${(icon as any).props?.className ?? ''} ${className}`.trim(),
      });
    } catch {
      return icon;
    }
  }

  if (typeof icon === 'string') {
    const isImage = /\.(png|jpe?g|svg|webp)$/i.test(icon) || icon.startsWith('/icons/');
    if (isImage) {
      const src = icon.startsWith('/') ? icon : `/icons/${icon}`;
      return (
        <img
          src={src}
          alt={alt || 'persona'}
          className={`${className} rounded-full object-cover`}
        />
      );
    }
    return (
      <span className={`${className} text-2xl flex items-center justify-center`}>
        {icon}
      </span>
    );
  }

  return <span className={className}>?</span>;
}
