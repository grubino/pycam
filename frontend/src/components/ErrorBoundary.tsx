import { Component } from "react"
import type { ErrorInfo, ReactNode } from "react"
import { CircleAlert, RefreshCw } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

interface ErrorBoundaryState {
  error: Error | null
}

export class ErrorBoundary extends Component<
  { children: ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unhandled UI error", error, info)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="flex min-h-svh items-center justify-center bg-background p-8 text-foreground">
        <Card className="w-full max-w-lg">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CircleAlert className="size-5 text-destructive" />
              Something went wrong
            </CardTitle>
            <CardDescription>
              The interface hit an unexpected error. Your saved projects remain on the server.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <pre className="max-h-40 overflow-auto rounded-md bg-muted p-2 text-xs whitespace-pre-wrap">
              {this.state.error.message}
            </pre>
            <Button className="w-fit" onClick={() => window.location.reload()}>
              <RefreshCw data-icon="inline-start" />
              Reload application
            </Button>
          </CardContent>
        </Card>
      </div>
    )
  }
}
