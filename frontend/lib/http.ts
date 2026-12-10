import { NextResponse } from 'next/server';

export function json(data: unknown, status = 200) {
  return NextResponse.json(data, { status });
}

export function failure(message: string, status = 400, code = 'BAD_REQUEST') {
  return NextResponse.json({ error: { code, message } }, { status });
}
