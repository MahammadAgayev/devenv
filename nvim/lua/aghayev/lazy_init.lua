local lazypath = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
if not vim.loop.fs_stat(lazypath) then
  vim.fn.system({
    "git",
    "clone",
    "--filter=blob:none",
    "https://github.com/folke/lazy.nvim.git",
    "--branch=stable", -- latest stable release
    lazypath,
  })
end
vim.opt.rtp:prepend(lazypath)

-- lazy's rtp reset picks <prefix>/lib64/nvim when lib64 exists, which drops
-- the bundled parsers in <prefix>/lib/nvim (e.g. markdown on devpods)
local nvim_lib = vim.fn.fnamemodify(vim.v.progpath, ":p:h:h") .. "/lib/nvim"

require("lazy").setup({
    spec = "aghayev.lazy",
    change_detection = { notify = false },
    performance = {
        rtp = { paths = vim.uv.fs_stat(nvim_lib) and { nvim_lib } or {} },
    },
})
