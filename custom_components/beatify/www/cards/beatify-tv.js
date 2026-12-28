// The module is served by HA even when the parent is the Cast receiver.
const server = new URL(import.meta.url).origin;
const receiver = location.origin === 'https://cast.home-assistant.io';

class BeatifyTV extends HTMLElement {
    setConfig() {}
    getCardSize() { return 12; }

    set hass(value) {
        this.connection = value.connection;
        this.mount();
    }

    connectedCallback() {
        this.mount();
    }

    disconnectedCallback() {
        this.zoomSubscription?.then(unsubscribe => unsubscribe()).catch(() => {});
        this.zoomSubscription = null;
        if (this.onRendered) window.removeEventListener('message', this.onRendered);
        this.replaceChildren();
        this.frame = null;
    }

    mount() {
        if (!this.isConnected || this.frame || !this.connection) return;
        const frame = this.frame = document.createElement('iframe');
        frame.title = 'Beatify TV';
        frame.style.cssText = 'display:block;border:0;width:100%;height:100%';
        this.style.cssText = receiver
            ? 'display:block;position:fixed;inset:0;z-index:var(--z-sticky, 10);overflow:hidden;background:black'
            : 'display:block;height:calc(100vh - var(--header-height,56px))';
        if (receiver) {
            frame.allow = 'autoplay; screen-wake-lock';
            let showQr = true;
            const sendSettings = () => {
                if (this.frame === frame) {
                    frame.contentWindow?.postMessage({type: 'beatify:qr', visible: showQr}, server);
                }
            };
            frame.addEventListener('load', sendSettings);
            const send = msg => this.connection.sendMessagePromise(msg);
            const challenge = send({type: 'beatify/tv_mount'}).catch(() => null);
            const applySettings = ({zoom, show_qr}) => {
                if (typeof show_qr === 'boolean') {
                    showQr = show_qr;
                    sendSettings();
                }
                if (this.frame === frame && Number.isInteger(zoom) && zoom >= 70 && zoom <= 120) {
                    frame.style.transform = 'scale(' + zoom / 100 + ')';
                }
            };
            challenge.then(attempt => {
                if (!attempt?.display || this.frame !== frame) return;
                applySettings(attempt);
                this.zoomSubscription = this.connection.subscribeMessage(applySettings, {
                    type: 'beatify/tv_zoom', display: attempt.display
                });
                this.zoomSubscription.catch(() => {});
            });
            this.onRendered = async event => {
                if (event.origin !== server || event.source !== frame.contentWindow ||
                    event.data !== 'beatify:rendered') return;
                const attempt = await challenge;
                if (attempt?.token && this.frame === frame && frame.offsetHeight) {
                    window.removeEventListener('message', this.onRendered);
                    await send({type: 'beatify/tv_ready', token: attempt.token}).catch(() => {});
                }
            };
            window.addEventListener('message', this.onRendered);
        }
        frame.src = server + '/beatify/dashboard' + (receiver ? '?cast=1' : '');
        this.append(frame);
    }
}

if (!customElements.get('beatify-tv')) customElements.define('beatify-tv', BeatifyTV);
