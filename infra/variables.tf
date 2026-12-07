variable "aws_owner" {
  type        = string
  description = "The person responsible for this infrastructure (used in names and lookups)"
}

variable "region" {
  type    = string
  default = "eu-north-1"
}

variable "ec2_type" {
  type    = string
  default = "t3.micro"
}

variable "repo_url" {
  type        = string
  description = "Public Git URL the server clones the app from"
  default     = "https://github.com/xi94/flightask.git"
}

variable "ai_provider" {
  type        = string
  description = "gemini (Google Gemini API) or bedrock (AWS Bedrock)"
  default     = "gemini"

  validation {
    condition     = contains(["gemini", "bedrock"], var.ai_provider)
    error_message = "ai_provider must be gemini or bedrock."
  }
}

variable "gemini_model" {
  type        = string
  description = "Comma-separated: the first model is used, the next ones are fallbacks when it is overloaded"
  default     = "gemini-flash-lite-latest,gemini-flash-latest"
}

variable "bedrock_model_id" {
  type    = string
  default = "eu.amazon.nova-lite-v1:0"
}

# Secrets live in SSM Parameter Store as SecureString, created by hand –
# never in Git, never in Terraform code or state.
variable "param_prefix" {
  type    = string
  default = "/flightask"
}

# Same dynamic lookups as Level 4 iteration 7: no hard-coded IDs.
data "aws_ssm_parameter" "amazon_linux_ami_id" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-6.1-x86_64"
}

data "aws_vpc" "default" {
  default = true
}

data "aws_subnet" "default" {
  vpc_id = data.aws_vpc.default.id

  filter {
    name   = "availability-zone"
    values = [format("%sa", var.region)]
  }
}

variable "ssh_cidr" {
  type        = string
  description = "Your own public IP with /32 – the only address allowed to SSH in"
}

data "aws_caller_identity" "current" {}

locals {
  name      = format("flightask.%s", var.aws_owner)
  keypair   = format("devops.school.level3.%s", var.aws_owner)
  ami_id    = data.aws_ssm_parameter.amazon_linux_ami_id.value
  subnet_id = data.aws_subnet.default.id
}
