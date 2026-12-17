import type { BackgroundGeolocationPlugin, Location } from '@capacitor-community/background-geolocation'
import { registerPlugin } from '@capacitor/core'
import { LocalNotifications } from '@capacitor/local-notifications'
import { isApp } from './api'

export const BackgroundGeolocation = registerPlugin<BackgroundGeolocationPlugin>('BackgroundGeolocation')

const START_ATTEMPTS = 10
const BROWSER_EVERY_MS = 5_000

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

export const geoErrorText = (code: string | undefined, message: string) =>
  code === 'NOT_AUTHORIZED'
    ? 'Sem acesso à localização. Ligue o GPS, permita a localização precisa e inicie de novo.'
    : `Erro de localização: ${message}`

export type Fix = Pick<Location, 'latitude' | 'longitude' | 'accuracy' | 'time'>
type OnLocation = (fix: Fix) => void
type OnFail = (code: string | undefined, message: string) => void

/** No aplicativo, o GPS do Android; em /entregador/, o do navegador. */
export const createWatcher = (onLocation: OnLocation, onFail: OnFail) =>
  isApp ? new LocationWatcher(onLocation, onFail) : new BrowserWatcher(onLocation, onFail)

/**
 * Só funciona com a página aberta: por isso mantém a tela ligada. Pede uma posição
 * por vez, porque o navegador não avisa de novo quando o aparelho está parado.
 */
class BrowserWatcher {
  private run = 0
  private screen: WakeLockSentinel | null = null

  constructor(
    private readonly onLocation: OnLocation,
    private readonly onFail: OnFail,
  ) {}

  async start(_message: string) {
    const run = ++this.run
    if (!window.isSecureContext) {
      this.onFail(undefined, 'fora deste computador, o navegador só a libera em HTTPS.')
      return
    }
    document.addEventListener('visibilitychange', this.keepScreenOn)
    void this.keepScreenOn()
    while (run === this.run) {
      try {
        const { coords, timestamp } = await new Promise<GeolocationPosition>((resolve, reject) =>
          navigator.geolocation.getCurrentPosition(resolve, reject, {
            enableHighAccuracy: true,
            maximumAge: 0,
            timeout: 30_000,
          }),
        )
        if (run !== this.run) return
        const { latitude, longitude, accuracy } = coords
        this.onLocation({ latitude, longitude, accuracy, time: timestamp })
      } catch (error) {
        if (run !== this.run) return
        if ((error as GeolocationPositionError).code === 1) {
          this.onFail('NOT_AUTHORIZED', '')
          return
        }
        this.onFail(undefined, 'sem sinal. Tentando de novo.')
      }
      await wait(BROWSER_EVERY_MS)
    }
  }

  async stop() {
    this.run++
    document.removeEventListener('visibilitychange', this.keepScreenOn)
    const screen = this.screen
    this.screen = null
    await screen?.release().catch(() => undefined)
  }

  private keepScreenOn = async () => {
    if (document.visibilityState !== 'visible' || (this.screen && !this.screen.released)) return
    const run = this.run
    // Sem suporte ou com economia de bateria, a tela pode apagar; o envio volta com ela.
    const screen = await navigator.wakeLock?.request('screen').catch(() => null)
    if (run === this.run) this.screen = screen ?? null
    else void screen?.release()
  }
}

/** Recebe posições do Android também em segundo plano, com uma notificação fixa. */
class LocationWatcher {
  private watcherId: string | null = null
  private run = 0

  constructor(
    private readonly onLocation: OnLocation,
    private readonly onFail: OnFail,
  ) {}

  async start(message: string) {
    const run = ++this.run
    await this.remove()
    // Sem esta permissão o envio funciona, mas a notificação fixa não aparece.
    await LocalNotifications.requestPermissions().catch(() => undefined)
    if (run === this.run) await this.add(run, 1, message)
  }

  async stop() {
    this.run++
    await this.remove()
  }

  private async add(run: number, attempt: number, backgroundMessage: string) {
    const onError = async (code: string | undefined, message: string) => {
      // Logo após abrir o aplicativo, o serviço nativo pode não estar pronto.
      if (code === 'NOT_AUTHORIZED' || attempt >= START_ATTEMPTS) {
        this.onFail(code, message)
        return
      }
      await wait(500)
      if (run !== this.run) return
      await this.remove()
      await this.add(run, attempt + 1, backgroundMessage)
    }

    try {
      const id = await BackgroundGeolocation.addWatcher(
        {
          backgroundTitle: 'Enviando sua localização',
          backgroundMessage,
          requestPermissions: true,
          stale: false,
          distanceFilter: 0,
        },
        (location, error) => {
          if (run !== this.run) return
          if (error) void onError(error.code, error.message)
          else if (location) this.onLocation(location)
        },
      )
      if (run === this.run) this.watcherId = id
      else await BackgroundGeolocation.removeWatcher({ id }).catch(() => undefined)
    } catch (error) {
      await onError(undefined, error instanceof Error ? error.message : String(error))
    }
  }

  private async remove() {
    const id = this.watcherId
    this.watcherId = null
    if (id) await BackgroundGeolocation.removeWatcher({ id }).catch(() => undefined)
  }
}
