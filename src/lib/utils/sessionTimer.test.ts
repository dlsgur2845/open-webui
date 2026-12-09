import { describe, expect, it } from 'vitest';

import { describeRemaining, formatRemaining } from './sessionTimer';

describe('formatRemaining', () => {
	it('1시간 미만은 두 자리 분:초', () => {
		expect(formatRemaining(0)).toBe('00:00');
		expect(formatRemaining(9)).toBe('00:09');
		expect(formatRemaining(178)).toBe('02:58');
		expect(formatRemaining(3599)).toBe('59:59');
	});

	it('1시간 이상은 시:분:초', () => {
		expect(formatRemaining(3600)).toBe('1:00:00');
		expect(formatRemaining(3661)).toBe('1:01:01');
		expect(formatRemaining(8 * 3600 - 1)).toBe('7:59:59');
		expect(formatRemaining(86399)).toBe('23:59:59');
	});

	it('하루 이상은 일·시간', () => {
		expect(formatRemaining(86400)).toBe('1일');
		expect(formatRemaining(86400 + 3600 * 5 + 59)).toBe('1일 5시간');
		expect(formatRemaining(7 * 86400)).toBe('7일');
	});

	it('음수·소수·숫자가 아닌 값에도 깨지지 않는다', () => {
		expect(formatRemaining(-5)).toBe('00:00');
		expect(formatRemaining(59.9)).toBe('00:59');
		expect(formatRemaining(Number.NaN)).toBe('00:00');
	});
});

describe('describeRemaining', () => {
	it('말로 읽히는 형태', () => {
		expect(describeRemaining(48)).toBe('48초');
		expect(describeRemaining(178)).toBe('2분 58초');
		expect(describeRemaining(3600)).toBe('1시간');
		expect(describeRemaining(3725)).toBe('1시간 2분');
		expect(describeRemaining(86400 + 7200)).toBe('1일 2시간');
		expect(describeRemaining(0)).toBe('0초');
	});
});
