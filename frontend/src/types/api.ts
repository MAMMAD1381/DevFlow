import type { components } from './openapi'

export type UserCreate = components['schemas']['UserCreate']
export type UserLogin = components['schemas']['UserLogin']
export type UserUpdate = components['schemas']['UserUpdate']
export type UserResponse = components['schemas']['UserResponse']
export type TokenResponse = components['schemas']['TokenResponse']
export type RefreshRequest = components['schemas']['RefreshRequest']
export type OAuthExchangeRequest = components['schemas']['OAuthExchangeRequest']
export type SignupPendingResponse = components['schemas']['SignupPendingResponse']
export type SignupVerifyRequest = components['schemas']['SignupVerifyRequest']
export type SignupResendRequest = components['schemas']['SignupResendRequest']
export type EmailChangeSendOtpRequest = components['schemas']['EmailChangeSendOtpRequest']
export type EmailChangeVerifyRequest = components['schemas']['EmailChangeVerifyRequest']
export type OtpSentResponse = components['schemas']['OtpSentResponse']
export type PhoneSendOtpRequest = components['schemas']['PhoneSendOtpRequest']
export type PhoneVerifyRequest = components['schemas']['PhoneVerifyRequest']
export type PasswordForgotRequest = components['schemas']['PasswordForgotRequest']
export type PasswordResetRequest = components['schemas']['PasswordResetRequest']

export type WordCreate = components['schemas']['WordCreate']
export type WordUpdate = components['schemas']['WordUpdate']
export type WordResponse = components['schemas']['WordResponse']
export type DueWordResponse = components['schemas']['DueWordResponse']
export type WordPaginatedResponse = components['schemas']['WordPaginatedResponse']
export type DueWordPaginatedResponse = components['schemas']['DueWordPaginatedResponse']

export type ReviewCreate = components['schemas']['ReviewCreate']
export type ReviewRating = ReviewCreate['rating']
export type ReviewResponse = components['schemas']['ReviewResponse']
export type ReviewHistoryResponse = components['schemas']['ReviewHistoryResponse']
export type ReviewHistoryPaginatedResponse = components['schemas']['ReviewHistoryPaginatedResponse']

export type ValidationErrorItem = components['schemas']['ValidationError']
export type HTTPValidationError = components['schemas']['HTTPValidationError']

export interface ApiErrorBody {
  detail?: string | ValidationErrorItem[] | Record<string, unknown>
}

export interface NotificationItem {
  id: string
  type?: string
  message: string
  receivedAt: string
}
