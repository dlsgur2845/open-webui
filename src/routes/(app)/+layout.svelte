<script lang="ts">
	import { toast } from 'svelte-sonner';
	import { onMount, onDestroy, tick, getContext, setContext } from 'svelte';
	import type { AppLayoutContext } from '$lib/types';

	import { afterNavigate, beforeNavigate, goto, pushState, replaceState } from '$app/navigation';
	import { page } from '$app/stores';
	import { fade } from 'svelte/transition';

	import { getBackendConfig, getModels, getVersionUpdates } from '$lib/apis';
	import { getTools } from '$lib/apis/tools';
	import { getSkills } from '$lib/apis/skills';
	import { getFunctions } from '$lib/apis/functions';
	import { getFolders } from '$lib/apis/folders';
	import {
		getSessionUser,
		getLogoutRedirectUrl,
		refreshSession,
		userSignOut
	} from '$lib/apis/auths';
	import { getBanners } from '$lib/apis/configs';
	import { getMachines } from '$lib/apis/machines';
	import { setAppFontFamily, setTextScale } from '$lib/utils/text-scale';

	import { WEBUI_VERSION, WEBUI_API_BASE_URL, WEBUI_BUILD_CHANNEL } from '$lib/constants';
	import { compareVersion } from '$lib/utils';

	import {
		sessionExtend,
		sessionTimer,
		sessionTimerHosts,
		config,
		user,
		settings,
		models,
		knowledge,
		tools,
		skills,
		socket,
		onSocketRestored,
		functions,
		tags,
		banners,
		showSettings,
		showChangelog,
		temporaryChat,
		machines,
		selectedMachineId,
		showSearch,
		showSidebar,
		showTabs,
		mobile,
		chatId,
		chats,
		folders,
		refreshActivity,
		refreshActiveFolders
	} from '$lib/stores';

	import Sidebar from '$lib/components/layout/Sidebar.svelte';
	import Chat from '$lib/components/chat/Chat.svelte';
	import { pageTabKey } from '$lib/components/chat/Tabs/tabs';
	import ChangelogModal from '$lib/components/ChangelogModal.svelte';
	import UserProfileModal from '$lib/components/UserProfileModal.svelte';
	import AgreementModal from '$lib/components/AgreementModal.svelte';
	import AccountPending from '$lib/components/layout/Overlay/AccountPending.svelte';
	import SessionTimeoutModal from '$lib/components/layout/Overlay/SessionTimeoutModal.svelte';
	import UpdateInfoToast from '$lib/components/layout/UpdateInfoToast.svelte';
	import SettingsModal from '$lib/components/chat/SettingsModal.svelte';
	import Spinner from '$lib/components/common/Spinner.svelte';
	import SessionTimer from '$lib/components/layout/SessionTimer.svelte';
	import { loadKeybindings, matchKeybinding, Shortcut } from '$lib/shortcuts';
	import { canUseTemporaryChats } from '$lib/utils/settings-access';
	import { parseSettingsPath, settingsPath } from '$lib/utils/settings-routes';

	let showTimeoutModal = false;
	let showAgreement = false;

	// Token Refresh State
	let lastRefresh = Date.now();
	let clockSkew = 0;
	let tokenDuration = 60 * 60; // Default 1 hour

	// Auto refresh on user activity (sliding session): a user action while the
	// token is past half of its lifetime triggers a renewal — no activity
	// window is tracked, only the moment of actual use counts.
	const MIN_AUTO_REFRESH_INTERVAL = 10 * 1000; // ms - minimum gap between auto refresh attempts (spaces out retries on failure)
	let autoRefreshInFlight = false;
	let lastAutoRefreshAttempt = 0;
	let timerInterval: ReturnType<typeof setInterval> | null = null;
	// Tokens live in sessionStorage (per tab) while the backend enforces a single
	// JTI per user, so a refresh in one tab invalidates every other tab's token.
	// Broadcast refreshed tokens so all tabs stay on the current one.
	let sessionChannel: BroadcastChannel | null = null;

	const i18n = getContext('i18n');
	const getUserSettings = getContext<(token: string) => Promise<any>>('getUserSettings');
	let profileUserId: string | null = null;
	const appLayout = setContext<AppLayoutContext>('appLayout', {
		openProfile: (userId) => (profileUserId = userId)
	});

	let ready = false;
	let loaded = false;
	// Settings (including the admin panels) mount on first open, then stay mounted.
	let settingsRequested = false;
	$: if ($showSettings) settingsRequested = true;
	$: routeHasTabs = [
		'/(app)',
		'/(app)/c/[id]',
		'/(app)/folders/[folderId]',
		'/(app)/teams/[id]'
	].includes($page.route.id ?? '');
	$: usePageTabs = !routeHasTabs && !!pageTabKey($page.url);

	let version;
	let handledSettingsUrl = '';

	const clearChatInputStorage = () => {
		const chatInputKeys = Object.keys(localStorage).filter((key) => key.startsWith('chat-input'));
		if (chatInputKeys.length > 0) {
			chatInputKeys.forEach((key) => {
				localStorage.removeItem(key);
			});
		}
	};

	const setUserSettings = async (cb?: () => Promise<void>) => {
		const userSettings = await getUserSettings(sessionStorage.token);

		if (userSettings?.ui) {
			settings.set(userSettings.ui);
		}
		loadKeybindings(userSettings?.keybindings);

		setTextScale($settings?.textScale ?? 1);
		setAppFontFamily($settings?.fontFamily ?? null);

		if (cb) {
			await cb();
		}
	};

	const setModels = async () => {
		models.set(await getModels(sessionStorage.token));
	};

	const refreshMachines = async () => {
		if (!$config?.features?.enable_tool_servers) {
			machines.set([]);
			return;
		}
		const userId = $user?.id;
		if (!userId || !sessionStorage.token) return;
		const systemMachines = await getMachines(sessionStorage.token);
		if ($user?.id !== userId || !$config?.features?.enable_tool_servers) return;
		machines.set(
			systemMachines.map((machine) => ({
				...machine,
				url: `${WEBUI_API_BASE_URL}/machines/${machine.id}`,
				key: sessionStorage.token
			}))
		);
	};

	const setBanners = async () => {
		const bannersData = await getBanners(sessionStorage.token);
		banners.set(bannersData);
	};

	const setTools = async () => {
		const toolsData = await getTools(sessionStorage.token);
		tools.set(toolsData);
	};

	const refreshAccess = async () => {
		if (!sessionStorage.token) return;
		try {
			const sessionUser = await getSessionUser(sessionStorage.token);
			if (!sessionUser || !sessionStorage.token) return;

			const hadAccess = ['user', 'admin'].includes($user?.role);
			const hasAccess = ['user', 'admin'].includes(sessionUser.role);
			if (hadAccess !== hasAccess) {
				location.href = '/';
				return;
			}

			user.set(sessionUser);
			if (!hasAccess) {
				return;
			}
			if (
				$user?.role !== 'admin' &&
				$user?.permissions?.chat?.temporary &&
				$user?.permissions?.chat?.temporary_enforced &&
				!$chatId
			) {
				temporaryChat.set(true);
			}
			const results = await Promise.allSettled([
				getBackendConfig().then((value) => config.set(value)),
				setModels(),
				setTools(),
				refreshMachines(),
				getSkills(sessionStorage.token).then((value) => skills.set(value)),
				getFolders(sessionStorage.token)
					.catch(() => [])
					.then((value) => folders.set(value))
			]);
			for (const result of results) {
				if (result.status === 'rejected') console.error('Unable to refresh access', result.reason);
			}
		} catch (error) {
			console.error('Unable to refresh permissions', error);
		}
	};

	onMount(() => {
		const socketInstance = $socket;
		const changed = () => {
			void refreshMachines().catch((error) => console.error('Unable to refresh terminals', error));
		};
		const eventHandler = (event: { data?: { type?: string } }) => {
			if (event?.data?.type === 'machines:changed') {
				changed();
				// Tether devices also bring the user's own models and tool servers.
				void setModels().catch((error) => console.error('Unable to refresh models', error));
				void setTools().catch((error) => console.error('Unable to refresh tools', error));
			} else if (event?.data?.type === 'access:updated') void refreshAccess();
		};
		socketInstance?.on('events', eventHandler);
		const unsubscribe = onSocketRestored(changed);
		return () => {
			socketInstance?.off('events', eventHandler);
			unsubscribe();
		};
	});

	const openSettingsFromUrl = async () => {
		const requestedSettings = $page.url.searchParams.get('settings');
		if (!requestedSettings) {
			// Param handled and stripped; allow the same deep link to be
			// handled again later in this session.
			handledSettingsUrl = '';
			return;
		}

		const urlKey = `${$page.url.pathname}${$page.url.search}${$page.url.hash}`;
		if (handledSettingsUrl === urlKey) {
			return;
		}
		handledSettingsUrl = urlKey;

		const tab =
			requestedSettings.startsWith('admin:') && $user?.role !== 'admin'
				? 'general'
				: requestedSettings;
		const itemId = $page.url.searchParams.get('item');

		// Strip the params before opening: opening adds the settings address to history, and
		// this replace would otherwise overwrite it.
		const params = new URLSearchParams($page.url.searchParams);
		params.delete('settings');
		params.delete('item');
		const query = params.toString();
		await goto(`${$page.url.pathname}${query ? `?${query}` : ''}${$page.url.hash}`, {
			replaceState: true,
			noScroll: true,
			keepFocus: true
		});

		showSettings.set(itemId ? { tab, state: { id: itemId } } : tab);
	};

	// Settings has its own address. Opening it adds one history entry, switching tabs replaces
	// it, and closing steps back off it, so Back closes settings in one step.
	let settingsEntry = false;
	let settingsOpen = false;
	let stepBackPending = false;
	let leavingSettings = false;

	const syncSettingsUrl = (tab: string) => {
		const path = settingsPath(tab);
		if (settingsEntry) {
			// Keep the home page's address if a removed chat moved the page here (see below).
			if (parseSettingsPath(location.pathname) && location.pathname !== path)
				replaceState(path, { ...$page.state, settings: true });
		} else {
			pushState(path, { ...$page.state, settings: true });
			// $page only reports this push on the next history change, so record the entry now.
			settingsEntry = true;
		}
	};

	$: onSettingsEntry(!!$page.state.settings);
	const onSettingsEntry = (entry: boolean) => {
		if (entry === settingsEntry) return;
		// A page that was still loading when settings opened has now arrived under it: stay open.
		if (!entry && $showSettings && parseSettingsPath(location.pathname)) {
			replaceState('', { ...$page.state, settings: true });
			return;
		}
		settingsEntry = entry;
		if (!entry) {
			// Left the settings entry: Back, or the step back taken when settings closed.
			if (stepBackPending) stepBackPending = false;
			else if ($showSettings) showSettings.set(false);
		} else if (!$showSettings) {
			// Forward (or Back) onto a settings entry reopens it on that tab.
			showSettings.set(parseSettingsPath(location.pathname)?.tab ?? 'general');
		}
	};

	$: onSettingsOpen(!!$showSettings);
	const onSettingsOpen = (open: boolean) => {
		if (open === settingsOpen) return;
		settingsOpen = open;
		if (!open && settingsEntry && !leavingSettings) {
			// Removing the open chat moves the page under settings onto this entry, and the
			// entry behind it is that removed chat: stay here and only drop the settings state.
			if (parseSettingsPath(location.pathname)) {
				stepBackPending = true;
				history.back();
			} else {
				replaceState('', { ...$page.state, settings: false });
			}
		}
	};

	// Following a link out of settings keeps the settings entry behind it in history.
	beforeNavigate((navigation) => {
		if (navigation.type !== 'popstate' && !navigation.willUnload && settingsEntry)
			leavingSettings = true;
	});
	afterNavigate(() => {
		leavingSettings = false;
	});

	const gotoAuth = async () => {
		const currentUrl = `${$page.url.pathname}${$page.url.search}`;
		await goto(`/auth?redirect=${encodeURIComponent(currentUrl)}`);
	};

	// Helper functions defined at top-level
	// 사용자 조작(click, keydown, touchstart, scroll)마다 호출:
	// 실제 사용 시점에만, 토큰 수명의 절반이 지난 경우에만 세션을 갱신한다.
	// 마우스 포인터 이동(mousemove)은 수동적 동작이라 갱신 트리거에서 제외.
	// attemptAutoRefresh가 고빈도 이벤트를 스로틀링한다.
	const onUserActivity = () => {
		if (!$user?.expires_at) {
			return;
		}
		const diff = $user.expires_at - (Math.floor(Date.now() / 1000) - clockSkew);
		if (diff > 0 && diff <= Math.floor(tokenDuration / 2)) {
			attemptAutoRefresh();
		}
	};

	const calculateClockSkew = (serverTimestamp: number) => {
		if (serverTimestamp) {
			const now = Math.floor(Date.now() / 1000);
			clockSkew = now - serverTimestamp;
			console.log('Clock skew:', clockSkew);
		}
	};

	const adoptRefreshedToken = (res: any) => {
		sessionStorage.token = res.token;
		// 소켓 세션이 들고 있는 토큰도 새 것으로 바꾼다. 서버는 소켓 토큰을 30초마다 다시 검증하고
		// 갱신할 때마다 세션 ID(JTI)가 바뀌므로, 알려 주지 않으면 갱신 직후 소켓이 끊겼다가 다시 붙는다.
		$socket?.emit('user-join', { auth: { token: res.token } });
		if (res.expires_at) {
			user.update((u: any) => ({ ...u, expires_at: res.expires_at }));

			if (res.server_timestamp) {
				tokenDuration = res.expires_at - res.server_timestamp;
			}
		}
		if (res.server_timestamp) {
			calculateClockSkew(res.server_timestamp);
		}
		lastRefresh = Date.now();
		showTimeoutModal = false;
	};

	// Coalesce concurrent callers (timer, manual button, modal extend) onto one
	// request: the backend rotates the JTI on every refresh, so parallel refreshes
	// can leave the stored token and the DB JTI out of sync.
	let refreshPromise: Promise<void> | null = null;
	const refreshSessionHelper = () => {
		if (refreshPromise) {
			return refreshPromise;
		}
		refreshPromise = (async () => {
			if (!sessionStorage.token) {
				return;
			}
			try {
				const res = await refreshSession(sessionStorage.token);
				if (res && res.token) {
					adoptRefreshedToken(res);
					sessionChannel?.postMessage({
						type: 'token-refreshed',
						// 받는 탭이 같은 계정일 때만 쓰도록 계정 ID 를 함께 보낸다
						user_id: $user?.id,
						token: res.token,
						expires_at: res.expires_at,
						server_timestamp: res.server_timestamp
					});
				}
			} catch (err: any) {
				console.error('Refresh failed:', err);
				if (err?.status === 401) {
					localStorage.removeItem('token');
					sessionStorage.removeItem('token');
					user.set(null);
					window.location.href = '/auth';
				}
			}
		})().finally(() => {
			refreshPromise = null;
		});
		return refreshPromise;
	};

	// Chat shortcuts act on the chat that has focus, otherwise the main chat. Chat tabs sit
	// inside the main chat, so an element belongs to the nearest [data-chat] around it.
	const chatElements = <T extends HTMLElement = HTMLElement>(selector: string): T[] => {
		const chat =
			document.activeElement?.closest('[data-chat]') ??
			document.querySelector('[data-chat="main"]');
		if (chat?.querySelector('[data-main-chat-pane]')?.classList.contains('hidden')) return [];
		return [...document.querySelectorAll<T>(selector)].filter(
			(el) => !chat || el.closest('[data-chat]') === chat
		);
	};

	const chatInput = () => {
		const id = chatElements('[data-composer-id]')[0]?.dataset.composerId;
		return id ? document.getElementById(id) : null;
	};

	const navigateChat = async (direction: -1 | 1) => {
		if (!$chats?.length) return;

		const currentIndex = $chats.findIndex((chat) => chat.id === $chatId);
		const nextChat = currentIndex === -1 ? $chats[0] : $chats[currentIndex + direction];

		if (nextChat) {
			await goto(`/c/${nextChat.id}`);
		}
	};

	onMount(async () => {
		if ($user === undefined || $user === null) {
			await gotoAuth();
			return;
		}
		ready = true;
		if (!['user', 'admin'].includes($user?.role)) {
			return;
		}

		// 로그인/세션 응답의 server_timestamp로 시계 차이를 즉시 보정한다.
		// 첫 토큰 갱신 전까지 clockSkew=0이면, 서버 시계가 브라우저보다 느릴 때
		// 아래 1초 타이머가 만료로 오판해 로그인 직후 바로 로그아웃되는 문제가 있었다.
		if ($user?.server_timestamp) {
			calculateClockSkew($user.server_timestamp);
			if ($user?.expires_at) {
				tokenDuration = $user.expires_at - $user.server_timestamp;
			}
		}
		// 토큰 전체 수명은 서버 설정값이 기준이다. 위 값은 새로고침으로 들어온 경우
		// "남은 시간"일 뿐이라, 설정값이 있으면 그것으로 덮어쓴다(자동 갱신 임계 = 수명의 절반).
		// 이후에는 갱신 응답(adoptRefreshedToken)이 최신 값으로 유지한다.
		if ($config?.features?.jwt_expires_in) {
			const configDuration = parseFloat($config.features.jwt_expires_in);
			if (!isNaN(configDuration) && configDuration > 0) {
				tokenDuration = configDuration;
			}
		}

		// 세션 타이머·자동 갱신은 설정/모델 로딩 성공 여부와 무관하게 걸려 있어야 하므로
		// (아래 setUserSettings 실패 시 onMount가 조기 종료된다) 여기서 먼저 등록한다.
		startSessionWatch();

		clearChatInputStorage();
		// Requested beside settings. The page is drawn once settings are in;
		// each of these shows up when it arrives.
		void setBanners().catch((e) => console.error('Failed to load banners:', e));
		// The new-chat page lists these under the composer; started now so they're in before it draws.
		void refreshActivity(sessionStorage.token);
		void refreshActiveFolders(sessionStorage.token);
		const lists = Promise.all([
			setTools().catch((e) => console.error('Failed to load tools:', e)),
			refreshMachines().catch((e) => console.error('Failed to load machines:', e)),
			// The chat needs these to apply a model's defaults; without them here it
			// fetches them one after the other during set-up.
			getFunctions(sessionStorage.token)
				.then((value) => functions.set(value))
				.catch((e) => console.error('Failed to load functions:', e)),
			getSkills(sessionStorage.token)
				.then((value) => skills.set(value))
				.catch((e) => console.error('Failed to load skills:', e))
		]);
		const modelList = getModels(sessionStorage.token).catch((e) => {
			console.error('Failed to load models:', e);
			// Loaded, with nothing to list: null would mean the list is still on its way.
			return [];
		});
		try {
			await setUserSettings();
		} catch (e) {
			console.error('Failed to load user settings:', e);
			toast.error($i18n.t('Failed to load Interface settings'));
			return;
		}

		const setupKeyboardShortcuts = () => {
			document.addEventListener('keydown', async (event) => {
				if ($settings?.keyboardShortcuts === false) {
					return;
				}

				const shortcut = matchKeybinding(event);
				if (shortcut === Shortcut.SEARCH) {
					console.log('Shortcut triggered: SEARCH');
					event.preventDefault();
					showSearch.set(!$showSearch);
				} else if (shortcut === Shortcut.NEW_CHAT) {
					console.log('Shortcut triggered: NEW_CHAT');
					event.preventDefault();
					document.getElementById('sidebar-new-chat-button')?.click();
				} else if (shortcut === Shortcut.FOCUS_INPUT) {
					console.log('Shortcut triggered: FOCUS_INPUT');
					event.preventDefault();
					(
						chatElements('[data-composer-id]')
							.map((el) => document.getElementById(el.dataset.composerId ?? ''))
							.find((el) => el?.offsetParent) ?? chatInput()
					)?.focus();
				} else if (shortcut === Shortcut.COPY_LAST_CODE_BLOCK) {
					console.log('Shortcut triggered: COPY_LAST_CODE_BLOCK');
					event.preventDefault();
					chatElements('.copy-code-button').at(-1)?.click();
				} else if (shortcut === Shortcut.COPY_LAST_RESPONSE) {
					console.log('Shortcut triggered: COPY_LAST_RESPONSE');
					event.preventDefault();
					chatElements('.copy-response-button').at(-1)?.click();
				} else if (shortcut === Shortcut.TOGGLE_SIDEBAR) {
					console.log('Shortcut triggered: TOGGLE_SIDEBAR');
					event.preventDefault();
					showSidebar.set(!$showSidebar);
				} else if (shortcut === Shortcut.NAVIGATE_CHAT_UP) {
					console.log('Shortcut triggered: NAVIGATE_CHAT_UP');
					event.preventDefault();
					await navigateChat(-1);
				} else if (shortcut === Shortcut.NAVIGATE_CHAT_DOWN) {
					console.log('Shortcut triggered: NAVIGATE_CHAT_DOWN');
					event.preventDefault();
					await navigateChat(1);
				} else if (shortcut === Shortcut.TOGGLE_CONTROLS) {
					console.log('Shortcut triggered: TOGGLE_CONTROLS');
					event.preventDefault();
					showTabs.set(!$showTabs);
				} else if (shortcut === Shortcut.DELETE_CHAT) {
					console.log('Shortcut triggered: DELETE_CHAT');
					event.preventDefault();
					chatElements('#delete-chat-button')[0]?.click();
				} else if (shortcut === Shortcut.OPEN_SETTINGS) {
					console.log('Shortcut triggered: OPEN_SETTINGS');
					event.preventDefault();
					showSettings.set(!$showSettings);
				} else if (shortcut === Shortcut.SHOW_SHORTCUTS) {
					console.log('Shortcut triggered: SHOW_SHORTCUTS');
					event.preventDefault();
					showSettings.set('shortcuts');
				} else if (shortcut === Shortcut.OPEN_MODEL_SELECTOR) {
					console.log('Shortcut triggered: OPEN_MODEL_SELECTOR');
					event.preventDefault();
					chatElements('#model-selector-model-button')[0]?.click();
				} else if (shortcut === Shortcut.NEW_TEMPORARY_CHAT) {
					console.log('Shortcut triggered: NEW_TEMPORARY_CHAT');
					event.preventDefault();
					if (!canUseTemporaryChats({ user: $user, config: null })) {
						return;
					}
					const temporary = !$temporaryChat;
					await goto('/');
					setTimeout(() => appLayout.initNewChat?.({ temporary }), 0);
				} else if (shortcut === Shortcut.GENERATE_MESSAGE_PAIR) {
					console.log('Shortcut triggered: GENERATE_MESSAGE_PAIR');
					event.preventDefault();
					chatElements('.generate-message-pair-button')[0]?.click();
				} else if (shortcut === Shortcut.ALLOW_TOOL_CALL) {
					const button = chatElements<HTMLButtonElement>('.tool-call-allow-button')
						.reverse()
						.find((el) => !el.disabled);
					if (button) {
						console.log('Shortcut triggered: ALLOW_TOOL_CALL');
						event.preventDefault();
						button.click();
					}
				} else if (shortcut === Shortcut.DENY_TOOL_CALL) {
					const button = chatElements<HTMLButtonElement>('.tool-call-deny-button')
						.reverse()
						.find((el) => !el.disabled);
					if (button) {
						console.log('Shortcut triggered: DENY_TOOL_CALL');
						event.preventDefault();
						button.click();
					}
				} else if (
					shortcut === Shortcut.REGENERATE_RESPONSE &&
					document.activeElement === chatInput()
				) {
					console.log('Shortcut triggered: REGENERATE_RESPONSE');
					event.preventDefault();
					chatElements('.regenerate-response-button').at(-1)?.click();
				}
			});
		};
		setupKeyboardShortcuts();

		// Check for version updates
		if (
			WEBUI_BUILD_CHANNEL === 'main' &&
			$user?.role === 'admin' &&
			$config?.features?.enable_version_update_check
		) {
			// Check if the user has dismissed the update toast in the last 24 hours
			if (localStorage.dismissedUpdateToast) {
				const dismissedUpdateToast = new Date(Number(localStorage.dismissedUpdateToast));
				const now = new Date();

				if (now - dismissedUpdateToast > 24 * 60 * 60 * 1000) {
					checkForVersionUpdates();
				}
			} else {
				checkForVersionUpdates();
			}
		}
		// Persist showTabs: track open/close state separately from saved size
		// chatControlsSize always retains the last width for openPane()
		await showTabs.set(!$mobile ? localStorage.showTabs === 'true' : false);
		showTabs.subscribe((value) => {
			localStorage.showTabs = value ? 'true' : 'false';
		});

		await tick();

		// 이용 동의(고지사항)는 브라우저 단위로 1회 받는다.
		if (!localStorage.getItem('agreedToTerms')) {
			showAgreement = true;
		}

		loaded = true;

		await lists;
		// selectedTerminalId is the former key.
		const storedMachineId = localStorage.selectedMachineId ?? localStorage.selectedTerminalId;
		delete localStorage.selectedTerminalId;
		if (storedMachineId) localStorage.selectedMachineId = storedMachineId;
		// Older tabs could save a missing machine as "undefined".
		if (localStorage.selectedMachineId === 'undefined') delete localStorage.selectedMachineId;
		selectedMachineId.set(
			$config?.features?.enable_tool_servers ? (localStorage.selectedMachineId ?? null) : null
		);

		// Set last: the chat sets itself up once the model list is in, and that set-up
		// reads tools, machines and the selected machine as well.
		models.set(await modelList);
	});

	// `$page.url` must be referenced here: `$:` only tracks variables used in
	// the statement itself, and reads inside openSettingsFromUrl don't count —
	// without it, client-side navigations to `?settings=...` are never handled.
	$: if (loaded && $page.url) {
		void openSettingsFromUrl();
	}

	$: if (ready && ($user === undefined || $user === null)) {
		void gotoAuth();
	}

	const startSessionWatch = () => {
		if (typeof BroadcastChannel !== 'undefined') {
			sessionChannel = new BroadcastChannel('session-token');
			sessionChannel.onmessage = (event: MessageEvent) => {
				const msg = event.data;
				// 같은 브라우저의 다른 탭에 다른 계정이 로그인해 있을 수 있다. 계정이 다르면 무시한다
				// (그대로 받으면 이 탭이 남의 토큰으로 바뀐다).
				if (
					msg?.type === 'token-refreshed' &&
					msg.token &&
					msg.user_id &&
					msg.user_id === $user?.id
				) {
					adoptRefreshedToken(msg);
				}
			};
		}

		window.addEventListener('keydown', onUserActivity);
		window.addEventListener('click', onUserActivity);
		window.addEventListener('touchstart', onUserActivity);
		// capture: true so scrolling inside nested containers (chat list, sidebar) counts too
		window.addEventListener('scroll', onUserActivity, true);

		sessionExtend.set(onManualRefresh);

		// Integrated Timer (check every second)
		timerInterval = setInterval(async () => {
			if ($user?.expires_at) {
				// Use server time for calculation: now - clockSkew
				const currentServerTime = Math.floor(Date.now() / 1000) - clockSkew;
				const diff = $user.expires_at - currentServerTime;

				const isVisible = document.visibilityState === 'visible';
				// warningThreshold: When to show the modal
				// If token duration > 60s, show at 60s remaining.
				// If token duration <= 60s, show at 10s remaining.
				const warningThreshold = tokenDuration > 60 ? 60 : 10;

				if (diff <= 0) {
					if (timerInterval) {
						clearInterval(timerInterval);
						timerInterval = null;
					}
					await logoutHandler();
					return;
				}

				// Auto refresh is event-driven (onUserActivity) — the timer only
				// handles expiry, the warning modal and the countdown badge.
				if (diff <= warningThreshold) {
					if (isVisible && !showTimeoutModal) {
						showTimeoutModal = true;
					}
				} else {
					if (showTimeoutModal) {
						showTimeoutModal = false;
					}
				}

				modalCountdown = Math.max(0, diff);

				// 표시는 SessionTimer 가 맡는다. 강조는 경고 창이 뜨는 구간과 맞춘다.
				remainingSeconds = diff;
				isExpiringSoon = diff <= warningThreshold;
			} else {
				remainingSeconds = null;
				isExpiringSoon = false;
			}
		}, 1000);
	};

	// onMount is async, so a cleanup function returned from it would be ignored —
	// teardown must live in onDestroy.
	onDestroy(() => {
		if (typeof window === 'undefined') {
			return;
		}
		window.removeEventListener('keydown', onUserActivity);
		window.removeEventListener('click', onUserActivity);
		window.removeEventListener('touchstart', onUserActivity);
		window.removeEventListener('scroll', onUserActivity, true);
		if (timerInterval) {
			clearInterval(timerInterval);
		}
		sessionExtend.set(null);
		sessionTimer.set(null);
		sessionChannel?.close();
	});

	const logoutHandler = async () => {
		let redirectUrl: string | null = null;
		try {
			const res = await userSignOut();
			redirectUrl = res?.redirect_url ?? null;
		} catch (e) {
			console.error(e);
		}
		// Fallback clearing just in case
		localStorage.removeItem('token');
		sessionStorage.removeItem('token');
		user.set(null);

		// Force reload to clear state and ensure clean logout
		window.location.href = getLogoutRedirectUrl(redirectUrl);
	};

	const attemptAutoRefresh = async () => {
		if (autoRefreshInFlight) {
			return;
		}
		const now = Date.now();
		if (now - lastAutoRefreshAttempt < MIN_AUTO_REFRESH_INTERVAL) {
			return;
		}
		lastAutoRefreshAttempt = now;
		autoRefreshInFlight = true;
		try {
			await refreshSessionHelper();
		} finally {
			autoRefreshInFlight = false;
		}
	};

	let manualRefreshLoading = false;
	const onManualRefresh = async () => {
		if (manualRefreshLoading) return;
		manualRefreshLoading = true;
		await refreshSessionHelper();
		setTimeout(() => {
			manualRefreshLoading = false;
		}, 10000); // 10s cooldown
	};

	let remainingSeconds: number | null = null;
	let isExpiringSoon = false;

	// 상단 바의 타이머(SessionTimer)가 읽는 값. 연장 대기(10초) 상태도 함께 넘겨 버튼을 잠근다.
	$: sessionTimer.set(
		remainingSeconds === null
			? null
			: {
					remaining: remainingSeconds,
					expiringSoon: isExpiringSoon,
					busy: manualRefreshLoading
				}
	);
	let modalCountdown = 0;

	const checkForVersionUpdates = async () => {
		version = await getVersionUpdates(sessionStorage.token).catch((error) => {
			return {
				current: WEBUI_VERSION,
				latest: null
			};
		});
	};
</script>

{#if settingsRequested}
	<SettingsModal bind:show={$showSettings} onTabChange={syncSettingsUrl} />
{/if}
<!-- 변경 내역 모달: 로그인 시 자동 표시만 끈다(onMount의 showChangelog 트리거 제거).
	컴포넌트는 그대로 두어 설정 > 정보의 "새로운 기능 보기"는 동작한다. -->
<ChangelogModal bind:show={$showChangelog} />
<UserProfileModal bind:userId={profileUserId} />
<AgreementModal bind:show={showAgreement} />

{#if WEBUI_BUILD_CHANNEL === 'main' && version && compareVersion(version.latest, version.current) && ($settings?.showUpdateToast ?? true)}
	<div class=" absolute bottom-8 end-8 z-50" in:fade={{ duration: 100 }}>
		<UpdateInfoToast
			{version}
			on:close={() => {
				localStorage.setItem('dismissedUpdateToast', Date.now().toString());
				version = null;
			}}
		/>
	</div>
{/if}

{#if $sessionTimerHosts === 0}
	<!-- 로그아웃 타이머는 보통 상단 바 안(큰 화면: 탭 줄, 작은 화면: 채팅 상단 바)에 들어간다.
	     그런 바가 없는 화면에서만 오른쪽 위에 직접 띄운다. -->
	<div
		class="fixed top-1 right-2 z-40 rounded-lg bg-base-0/80 backdrop-blur-md dark:bg-base-900/80"
	>
		<SessionTimer />
	</div>
{/if}

{#if $user}
	<div class="app relative">
		<div
			class=" text-base-700 dark:text-base-100 bg-base-0 dark:bg-base-900 h-screen max-h-[100dvh] overflow-auto flex flex-row justify-end"
		>
			{#if !['user', 'admin'].includes($user?.role)}
				<AccountPending />
			{:else}
				<Sidebar />

				{#if loaded}
					<main class="contents">
						<div id="main-content" tabindex="-1" class="sr-only start-0 top-0"></div>
						{#if routeHasTabs || usePageTabs}
							<Chat
								initialPage={usePageTabs
									? $page.url.pathname + $page.url.search + $page.url.hash
									: ''}
							/>
						{/if}
						{#if !usePageTabs}<slot />{/if}
					</main>
				{:else}
					<div
						class="w-full flex-1 h-full flex items-center justify-center {$showSidebar
							? '  md:max-w-[calc(100%-var(--sidebar-width))]'
							: ' '}"
					>
						<Spinner className="size-5" />
					</div>
				{/if}
			{/if}
		</div>
	</div>
{/if}

<SessionTimeoutModal
	bind:show={showTimeoutModal}
	countdown={modalCountdown}
	on:extend={async () => {
		await refreshSessionHelper();
	}}
	on:logout={logoutHandler}
/>

<style>
	.loading {
		display: inline-block;
		clip-path: inset(0 1ch 0 0);
		animation: l 1s steps(3) infinite;
		letter-spacing: -0.5px;
	}

	@keyframes l {
		to {
			clip-path: inset(0 -1ch 0 0);
		}
	}

	pre[class*='language-'] {
		position: relative;
		overflow: auto;

		/* make space  */
		margin: 0.3125rem 0;
		padding: 1.75rem 0 1.75rem 1rem;
		border-radius: 0.625rem;
	}

	pre[class*='language-'] button {
		position: absolute;
		top: 0.3125rem;
		right: 0.3125rem;

		font-size: 0.9rem;
		padding: 0.15rem;
		background-color: #828282;

		border: ridge 1px #7b7b7c;
		border-radius: 0.3125rem;
		text-shadow: #c4c4c4 0 0 2px;
	}

	pre[class*='language-'] button:hover {
		cursor: pointer;
		background-color: #bcbabb;
	}
</style>
