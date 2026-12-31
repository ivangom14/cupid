import { useState } from 'react';

import type { PhoneCodeSent } from '@/contracts/api.generated';
import {
  AuthError,
  countryOf,
  DEFAULT_REGION,
  isPlausiblePhone,
  maskPhone,
  PHONE_MESSAGE,
} from '@/domain/auth';

import { useCountdown } from '../useCountdown';
import { useSubmit } from '../useSubmit';

/** Segundos de espera que pide el servidor con un 429 (0 si el error no es ese). */
export function retryAfter(error: unknown): number {
  if (!(error instanceof AuthError) || error.failure.kind !== 'api') return 0;
  return error.failure.code === 'rate_limited' ? (error.failure.retryAfterSeconds ?? 60) : 0;
}

/**
 * Pasos comunes de «número → código SMS» (entrar y vincular). El número y el código viven SOLO en
 * memoria: nunca en almacenamiento, parámetros de ruta ni logs.
 */
export function usePhoneFlow(
  requestCode: (phone: string, region: string) => Promise<PhoneCodeSent>,
) {
  const [step, setStep] = useState<'number' | 'code'>('number');
  const [region, setRegion] = useState(DEFAULT_REGION);
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [codeAttempted, setCodeAttempted] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  /** Número para el que corre la cuenta atrás de envío (la espera es por número). */
  const [waitingFor, setWaitingFor] = useState<string | null>(null);
  const send = useSubmit();
  const { left, restart } = useCountdown(0);

  const key = `${region}:${phone.replace(/[^0-9+]/g, '')}`;
  const wait = waitingFor === key ? left : 0;

  const request = async () => {
    setNotice(null);
    const result = await send.run(async () => {
      try {
        const sent = await requestCode(phone.trim(), region);
        setWaitingFor(key);
        restart(sent.resendAfterSeconds);
      } catch (error) {
        const seconds = retryAfter(error);
        if (seconds > 0) {
          setWaitingFor(key);
          restart(seconds);
        }
        throw error;
      }
    });
    return result.ok;
  };

  const sendFirst = async () => {
    setAttempted(true);
    if (!isPlausiblePhone(phone) || wait > 0) return;
    if (await request()) {
      setCode('');
      setCodeAttempted(false);
      setStep('code');
    }
  };

  const resend = async () => {
    if (wait > 0) return;
    if (await request()) setNotice('Te hemos enviado un código nuevo.');
  };

  const changeNumber = () => {
    setStep('number');
    setCode('');
    setNotice(null);
    send.setError(null);
  };

  return {
    step,
    region,
    setRegion,
    phone,
    setPhone,
    code,
    setCode,
    codeAttempted,
    setCodeAttempted,
    numberError: attempted && !isPlausiblePhone(phone) ? PHONE_MESSAGE : null,
    masked: maskPhone(phone, countryOf(region).dial),
    notice,
    wait,
    sending: send.busy,
    sendError: send.error,
    clearSendError: () => send.setError(null),
    sendFirst,
    resend,
    changeNumber,
  };
}

export type PhoneFlow = ReturnType<typeof usePhoneFlow>;
