variable "proje_id" {
  description = "Google Cloud proje kimliği"
  type        = string
}

variable "bolge" {
  description = "Bölge — europe-west1 (Belçika): Türkiye'ye yakın ve en düşük fiyat kademesinde"
  type        = string
  default     = "europe-west1"
}

variable "imaj" {
  description = "Cloud Build ile yüklenen imaj; boşsa yalnızca depo ve API'ler kurulur"
  type        = string
  default     = ""
}

variable "llm" {
  description = "Asistan beyni: yerel | claude (bulutta yerel model sunucusu yoktur)"
  type        = string
  default     = "yerel"
}

variable "faturalama_hesabi" {
  description = "Bütçe alarmı için faturalama hesabı kimliği (XXXXXX-XXXXXX-XXXXXX); boşsa alarm kurulmaz"
  type        = string
  default     = ""
}
