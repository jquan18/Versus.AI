'use client';

import React from 'react';
import Image from 'next/image';

interface PersonaIconProps {
  icon: string | React.ReactNode;
  className?: string;
  alt?: string;
}

export default function PersonaIcon({ icon, className = 'w-8 h-8', alt = '' }: Readonly<PersonaIconProps>) {
  if (React.isValidElement(icon)) {
    try {
      const existingClassName = (icon.props as Record<string, unknown>)?.className ?? '';
      return React.cloneElement(icon as React.ReactElement<{ className?: string }>, {
        className: `${existingClassName} ${className}`.trim(),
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
        <Image
          src={src}
          alt={alt || 'persona'}
          width={32}
          height={32}
          className={`${className} rounded-full object-cover`}
          unoptimized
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
