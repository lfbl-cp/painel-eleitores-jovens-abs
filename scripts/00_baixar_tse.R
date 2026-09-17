# Baixador via R/httr: contorna o bloqueio Akamai que trava requests/curl/PowerShell
# neste ambiente. Usa a mesma lista de fontes de config.py (mantida em sincronia manual).
# Uso: Rscript 00_baixar_tse.R [id1,id2,...]   (sem args = baixa todas)

# Rode este script com o diretório de trabalho em "painel eleitores jovens abs/"
destino_dir <- "dados_brutos/zips"
dir.create(destino_dir, recursive = TRUE, showWarnings = FALSE)

ua <- "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
CDN <- "https://cdn.tse.jus.br/estatistica/sead/odsele"

fontes <- list(
  C_detalhe_2024   = paste0(CDN, "/detalhe_votacao_secao/detalhe_votacao_secao_2024.zip"),
  A_locais_2024    = paste0(CDN, "/eleitorado_locais_votacao/eleitorado_local_votacao_2024.zip"),
  B_perfil_2026    = paste0(CDN, "/perfil_eleitor_secao/perfil_eleitor_secao_2026_PB.zip"),
  B2_locais_2026   = paste0(CDN, "/eleitorado_locais_votacao/eleitorado_local_votacao_2026.zip"),
  D_comp_abst_2024 = paste0(CDN, "/perfil_comparecimento_abstencao/perfil_comparecimento_abstencao_2024.zip")
)

args <- commandArgs(trailingOnly = TRUE)
if (length(args) > 0) {
  ids <- strsplit(args[1], ",")[[1]]
  fontes <- fontes[names(fontes) %in% ids]
}

baixar_um <- function(nome, url) {
  arquivo <- basename(url)
  destino <- file.path(destino_dir, arquivo)
  if (file.exists(destino)) {
    ok <- tryCatch({ utils::unzip(destino, list = TRUE); TRUE }, error = function(e) FALSE)
    if (ok) {
      cat(sprintf("[%s] já em cache e válido: %s (%.1f MB)\n", nome, arquivo, file.size(destino) / 1e6))
      return(invisible(TRUE))
    }
    cat(sprintf("[%s] cache inválido, rebaixando...\n", nome))
    unlink(destino)
  }
  cat(sprintf("[%s] baixando: %s\n", nome, url))
  t0 <- Sys.time()
  r <- tryCatch(
    httr::GET(url, httr::user_agent(ua), httr::write_disk(destino, overwrite = TRUE),
              httr::progress(), httr::timeout(3600)),
    error = function(e) { cat(sprintf("[%s] ERRO de rede: %s\n", nome, conditionMessage(e))); NULL }
  )
  if (is.null(r)) { unlink(destino); return(invisible(FALSE)) }
  dt <- as.numeric(Sys.time() - t0, units = "secs")
  if (httr::status_code(r) != 200) {
    cat(sprintf("[%s] HTTP %d\n", nome, httr::status_code(r)))
    unlink(destino)
    return(invisible(FALSE))
  }
  ok <- tryCatch({ utils::unzip(destino, list = TRUE); TRUE }, error = function(e) FALSE)
  if (!ok) {
    cat(sprintf("[%s] resposta não é um zip válido (bloqueio?); descartando.\n", nome))
    unlink(destino)
    return(invisible(FALSE))
  }
  cat(sprintf("[%s] OK: %s (%.1f MB em %.0fs)\n", nome, arquivo, file.size(destino) / 1e6, dt))
  invisible(TRUE)
}

resultado <- sapply(names(fontes), function(nm) baixar_um(nm, fontes[[nm]]))
cat("\nResumo:\n")
print(resultado)
