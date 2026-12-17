import type { BackgroundGeolocationPlugin, Location } from '@capacitor-community/background-geolocation'
import { registerPlugin } from '@capacitor/core'
import { LocalNotifications } from '@capacitor/local-notifications'

export type { Location }
export const BackgroundGeolocation = registerPlugin<BackgroundGeolocationPlugin>('BackgroundGeolocation')

const START_ATTEMPTS = 10

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

export const geoErrorText = (code: string | undefined, message: string) =>
  code === 'NOT_AUTHORIZED'
    ? 'Sem acesso à localização. Ligue o GPS, permita a localização precisa e inicie de novo.'
    : `Erro de localização: ${message}`

/** Recebe posições do Android também em segundo plano, com uma notificação fixa. */
export class LocationWatcher {
  private watcherId: string | null = null
  private run = 0

  constructor(
    private readonly onLocation: (location: Location) => void,
    private readonly onFail: (code: string | undefined, message: string) => void,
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
