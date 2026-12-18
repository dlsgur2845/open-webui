const pad = (n: number) => String(n).padStart(2, '0');

// 로그아웃까지 남은 시간을 표시용 글자로 바꾼다.
// 토큰 수명은 배포마다 다르다(분 단위일 수도, 시간 단위일 수도 있다). 어느 쪽이든 자릿수가 흔들리지 않게 한다.
//   1시간 미만  → mm:ss   (02:58)
//   1시간 이상  → h:mm:ss (1:00:00)
//   하루 이상   → N일 N시간
export const formatRemaining = (seconds: number): string => {
	const total = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0));
	const days = Math.floor(total / 86400);
	const hours = Math.floor((total % 86400) / 3600);
	const minutes = Math.floor((total % 3600) / 60);
	const secs = total % 60;

	if (days > 0) {
		return hours > 0 ? `${days}일 ${hours}시간` : `${days}일`;
	}
	if (hours > 0) {
		return `${hours}:${pad(minutes)}:${pad(secs)}`;
	}
	return `${pad(minutes)}:${pad(secs)}`;
};

// 화면 낭독기용: 숫자 나열 대신 말로 읽히게 한다.
export const describeRemaining = (seconds: number): string => {
	const total = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0));
	const days = Math.floor(total / 86400);
	const hours = Math.floor((total % 86400) / 3600);
	const minutes = Math.floor((total % 3600) / 60);
	const secs = total % 60;

	const parts: string[] = [];
	if (days > 0) parts.push(`${days}일`);
	if (hours > 0) parts.push(`${hours}시간`);
	if (days === 0 && minutes > 0) parts.push(`${minutes}분`);
	if (days === 0 && hours === 0) parts.push(`${secs}초`);
	return parts.join(' ');
};
