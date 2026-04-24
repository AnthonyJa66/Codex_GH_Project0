(function () {
    function formatError(error) {
        if (!error) {
            return "Unknown error";
        }
        if (typeof error === "string") {
            return error;
        }
        if (error instanceof Error) {
            return error.message || String(error);
        }
        if (typeof error === "object") {
            const parts = [];
            if (error.iErrorNum !== undefined) {
                parts.push(`iErrorNum=${error.iErrorNum}`);
            }
            if (error.errorCode !== undefined) {
                parts.push(`errorCode=${error.errorCode}`);
            }
            if (error.statusString) {
                parts.push(`status=${error.statusString}`);
            }
            if (error.subStatusCode) {
                parts.push(`subStatusCode=${error.subStatusCode}`);
            }
            if (error.message) {
                parts.push(`message=${error.message}`);
            }
            if (parts.length) {
                return parts.join(", ");
            }
            try {
                return JSON.stringify(error);
            } catch (_jsonError) {
                return String(error);
            }
        }
        return String(error);
    }

    function maskAuth(value) {
        if (!value) {
            return "";
        }
        const index = String(value).indexOf(":");
        if (index === -1) {
            return "********";
        }
        return `${String(value).slice(0, index)}:********`;
    }

    function createLogger(callback) {
        return function log(level, message, extra) {
            const payload = extra || {};
            if (level === "error") {
                console.error("[HIK_COMMON]", message, payload);
            } else if (level === "warn") {
                console.warn("[HIK_COMMON]", message, payload);
            } else {
                console.log("[HIK_COMMON]", message, payload);
            }
            if (typeof callback === "function") {
                callback(level, message, payload);
            }
        };
    }

    function getContainerSize(container) {
        if (!container) {
            throw new Error("播放器容器不存在。");
        }
        const rect = container.getBoundingClientRect();
        const width = Math.max(1, Math.round(rect.width || container.clientWidth || 0));
        const height = Math.max(1, Math.round(rect.height || container.clientHeight || 0));
        if (!width || !height) {
            throw new Error("播放器容器尺寸不可用。");
        }
        return { width, height };
    }

    function normalizeInitConfig(config, container) {
        const size = getContainerSize(container);
        return {
            basePath: config.demoBasePath,
            width: Math.max(640, size.width),
            height: Math.max(360, size.height),
        };
    }

    function validateInitConfig(config) {
        const missingKeys = ["containerId", "demoBasePath"]
            .filter((key) => !config[key]);
        if (missingKeys.length) {
            throw new Error(`播放器初始化缺少配置：${missingKeys.join(", ")}`);
        }
        if (typeof window.JSPlugin === "undefined") {
            throw new Error("未加载到 JSPlugin。");
        }
    }

    function validatePlayRequest(request) {
        const missingKeys = ["accessUrl", "playURL", "username", "password"]
            .filter((key) => !request[key]);
        if (missingKeys.length) {
            throw new Error(`播放缺少配置：${missingKeys.join(", ")}`);
        }
    }

    function nextFrame() {
        return new Promise(function (resolve) {
            window.requestAnimationFrame(function () {
                resolve();
            });
        });
    }

    function create(config) {
        validateInitConfig(config || {});

        const logger = createLogger(config.onLog);
        const container = document.getElementById(config.containerId);
        let player = null;
        let initialized = false;
        let isPlaying = false;
        let lastCameraId = "";
        let operationChain = Promise.resolve();

        async function ensureContainerReady() {
            for (let attempt = 0; attempt < 6; attempt += 1) {
                try {
                    const size = getContainerSize(container);
                    const computedStyle = window.getComputedStyle(container);
                    if (computedStyle.display !== "none" && computedStyle.visibility !== "hidden") {
                        logger("info", "container size", {
                            width: size.width,
                            height: size.height,
                            display: computedStyle.display,
                            visibility: computedStyle.visibility,
                            attempt,
                        });
                        return size;
                    }
                } catch (_error) {
                    // ignore and retry
                }
                await nextFrame();
                await new Promise(function (resolve) {
                    window.setTimeout(resolve, 40);
                });
            }
            throw new Error("播放器容器尺寸不可用。");
        }

        async function init() {
            if (initialized && player) {
                return player;
            }

            const size = await ensureContainerReady();
            const normalized = {
                basePath: config.demoBasePath,
                width: Math.max(640, size.width),
                height: Math.max(360, size.height),
            };
            logger("info", "container size", normalized);

            player = new window.JSPlugin({
                szId: config.containerId,
                iWidth: normalized.width,
                iHeight: normalized.height,
                iMaxSplit: 4,
                iCurrentSplit: 1,
                szBasePath: normalized.basePath,
                oStyle: {
                    border: "#243041",
                    borderSelect: "#2563eb",
                    background: "#020617",
                },
                bOnlySupportJSDecoder: true,
            });

            player.JS_SetWindowControlCallback({
                windowEventSelect(iWndIndex) {
                    logger("info", "window selected", { iWndIndex });
                },
                pluginErrorHandler(iWndIndex, iErrorCode, oError) {
                    logger("error", "plugin error", { iWndIndex, iErrorCode, oError });
                    if (typeof config.onPluginError === "function") {
                        config.onPluginError(iWndIndex, iErrorCode, oError);
                    }
                },
                performanceLack() {
                    logger("warn", "performance lack");
                    if (typeof config.onPerformanceLack === "function") {
                        config.onPerformanceLack();
                    }
                },
            });

            initialized = true;
            logger("info", "init success", { containerId: config.containerId, basePath: normalized.basePath });
            return player;
        }

        async function resize() {
            if (!player || typeof player.JS_Resize !== "function") {
                return;
            }
            try {
                const size = await ensureContainerReady();
                container.style.width = `${size.width}px`;
                container.style.height = `${size.height}px`;
                logger("info", "container size", size);
                player.JS_Resize(size.width, size.height);
            } catch (error) {
                logger("warn", "resize skipped", { error: error.message || String(error) });
            }
        }

        function scheduleResizeSync(delays) {
            const waitDelays = Array.isArray(delays) && delays.length
                ? delays
                : [0, 100, 300, 800];
            waitDelays.forEach(function (delay) {
                window.setTimeout(function () {
                    resize();
                }, delay);
            });
        }

        function stop() {
            if (!player || typeof player.JS_Stop !== "function" || !isPlaying) {
                return Promise.resolve();
            }
            logger("info", "stop previous stream", { iWndIndex: 0, cameraId: lastCameraId || "" });
            return player.JS_Stop(0).then(
                function () {
                    isPlaying = false;
                    return undefined;
                },
                function () {
                    isPlaying = false;
                    return undefined;
                },
            );
        }

        function play(request) {
            validatePlayRequest(request || {});
            operationChain = operationChain.catch(function () {
                return undefined;
            }).then(async function () {
                await init();
                await resize();

                const auth = `${request.username}:${request.password}`;
                logger("info", "prepare play", {
                    cameraId: request.cameraId || "",
                    wndId: 0,
                });
                logger("info", "play request params", {
                    accessUrl: request.accessUrl,
                    playURL: request.playURL,
                    auth: maskAuth(auth),
                    iWndIndex: 0,
                    cameraId: request.cameraId || "",
                });

                await stop();
                await new Promise(function (resolve) {
                    window.setTimeout(resolve, 80);
                });

                return player.JS_Play(
                    request.accessUrl,
                    {
                        playURL: request.playURL,
                        auth,
                    },
                    0,
                ).then(
                    function (result) {
                        isPlaying = true;
                        lastCameraId = request.cameraId || "";
                        logger("info", "play success", { iWndIndex: 0, cameraId: lastCameraId });
                        return result;
                    },
                    function (error) {
                        isPlaying = false;
                        logger("error", "play failed", {
                            iWndIndex: 0,
                            cameraId: request.cameraId || "",
                            error: formatError(error || "JS_Play Promise rejected"),
                        });
                        throw error;
                    },
                );
            });
            return operationChain;
        }

        function destroy() {
            if (!player) {
                return Promise.resolve();
            }
            const currentPlayer = player;
            player = null;
            initialized = false;
            isPlaying = false;
            lastCameraId = "";
            if (typeof currentPlayer.JS_DestroyWorker !== "function") {
                return Promise.resolve();
            }
            return currentPlayer.JS_DestroyWorker().then(
                function () {
                    return undefined;
                },
                function () {
                    return undefined;
                },
            );
        }

        return {
            init,
            play,
            stop,
            resize,
            scheduleResizeSync,
            destroy,
            getWindowIndex: function () {
                return 0;
            },
        };
    }

    window.HikCommonPlayer = {
        create,
        formatError,
    };
})();
